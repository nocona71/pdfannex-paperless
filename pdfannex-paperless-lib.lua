-- Helpers for pdfannex-resolver-paperless: JSON, files, SHA-256/MD5,
-- child processes and the private staging directory. No dependency on the
-- pdfannex repository. JSON, file and process quoting code is derived from
-- pdfannex's cli/pdfannex-lib.lua (LPPL 1.3c), via pdfannex-adapter-template.
local M = {}

---------------------------------------------------------------- JSON
local escapes = { ['"'] = '\\"', ['\\'] = '\\\\', ['\b'] = '\\b', ['\f'] = '\\f',
                  ['\n'] = '\\n', ['\r'] = '\\r', ['\t'] = '\\t' }

local function encode_string(s)
  return '"' .. s:gsub('[%c"\\]', function(c)
    return escapes[c] or string.format("\\u%04x", c:byte())
  end) .. '"'
end

local function is_array(t)
  local n = 0
  for _ in pairs(t) do n = n + 1 end
  return n == #t
end

-- Keys are sorted so output is deterministic (lockfile diffs stay small).
local function encode(v, indent, level)
  local t = type(v)
  if t == "string" then return encode_string(v) end
  if t == "number" or t == "boolean" then return tostring(v) end
  if t ~= "table" then error("cannot encode " .. t) end
  local nl, pad, padc, sep = "", "", "", ","
  if indent then
    nl = "\n"
    pad = string.rep(indent, level + 1)
    padc = string.rep(indent, level)
  end
  local parts = {}
  if next(v) == nil then return "[]" end
  if is_array(v) then
    for i, x in ipairs(v) do parts[i] = pad .. encode(x, indent, level + 1) end
    return "[" .. nl .. table.concat(parts, sep .. nl) .. nl .. padc .. "]"
  end
  local keys = {}
  for k in pairs(v) do keys[#keys + 1] = k end
  table.sort(keys)
  local colon = indent and ": " or ":"
  for i, k in ipairs(keys) do
    parts[i] = pad .. encode_string(k) .. colon .. encode(v[k], indent, level + 1)
  end
  return "{" .. nl .. table.concat(parts, sep .. nl) .. nl .. padc .. "}"
end

function M.json_encode(v, pretty)
  return encode(v, pretty and "  " or nil, 0)
end

function M.json_decode(s)
  local pos = 1
  local function fail(msg) error("invalid JSON at byte " .. pos .. ": " .. msg, 0) end
  local function skip() pos = s:find("[^ \t\r\n]", pos) or #s + 1 end
  local value
  local function str()
    local out = {}
    pos = pos + 1
    while true do
      local c = s:sub(pos, pos)
      if c == "" then fail("unterminated string") end
      if c == '"' then pos = pos + 1; return table.concat(out) end
      if c == "\\" then
        local e = s:sub(pos + 1, pos + 1)
        local map = { b = "\b", f = "\f", n = "\n", r = "\r", t = "\t",
                      ['"'] = '"', ["\\"] = "\\", ["/"] = "/" }
        if e == "u" then
          local hex = s:match("^%x%x%x%x", pos + 2) or fail("bad \\u escape")
          out[#out + 1] = utf8.char(tonumber(hex, 16))
          pos = pos + 6
        elseif map[e] then
          out[#out + 1] = map[e]; pos = pos + 2
        else fail("bad escape") end
      else
        out[#out + 1] = c; pos = pos + 1
      end
    end
  end
  function value()
    skip()
    local c = s:sub(pos, pos)
    if c == "{" then
      local obj = {}
      pos = pos + 1; skip()
      if s:sub(pos, pos) == "}" then pos = pos + 1; return obj end
      while true do
        skip()
        if s:sub(pos, pos) ~= '"' then fail("object key expected") end
        local k = str(); skip()
        if s:sub(pos, pos) ~= ":" then fail("':' expected") end
        pos = pos + 1
        obj[k] = value(); skip()
        local d = s:sub(pos, pos); pos = pos + 1
        if d == "}" then return obj end
        if d ~= "," then fail("',' or '}' expected") end
      end
    elseif c == "[" then
      local arr = {}
      pos = pos + 1; skip()
      if s:sub(pos, pos) == "]" then pos = pos + 1; return arr end
      while true do
        arr[#arr + 1] = value(); skip()
        local d = s:sub(pos, pos); pos = pos + 1
        if d == "]" then return arr end
        if d ~= "," then fail("',' or ']' expected") end
      end
    elseif c == '"' then return str()
    elseif s:find("^true", pos) then pos = pos + 4; return true
    elseif s:find("^false", pos) then pos = pos + 5; return false
    elseif s:find("^null", pos) then pos = pos + 4; return nil
    else
      local num = s:match("^-?%d+%.?%d*[eE]?[+-]?%d*", pos)
      if not num or num == "" then fail("unexpected character") end
      pos = pos + #num
      return tonumber(num)
    end
  end
  local result = value()
  skip()
  if pos <= #s then fail("trailing data") end
  return result
end


function M.read_file(path)
  local f, err = io.open(path, "rb")
  if not f then return nil, err end
  local data = f:read("a")
  f:close()
  return data
end

function M.write_file(path, data)
  local f, err = io.open(path, "wb")
  if not f then return nil, err end
  f:write(data)
  f:close()
  return true
end

-- sha2 is provided by texlua (LuaTeX).
function M.sha256_hex(data)
  return (sha2.digest256(data):gsub(".", function(c)
    return string.format("%02x", c:byte())
  end))
end

-- md5 is provided by texlua (LuaTeX). Paperless-ngx before 3.0 reports MD5.
function M.md5_hex(data)
  return md5.sumhexa(data)
end

-- Plausible PDF: header near the start, end-of-file marker near the end
-- (the same rule as the pdfannex CLI).
function M.looks_like_pdf(data)
  return data:sub(1, 1024):find("%%PDF%-") ~= nil
     and data:sub(-1024):find("%%%%EOF") ~= nil
end

---------------------------------------------------------------- processes
-- Derived from pdfannex's cli/pdfannex-lib.lua (run_process): arguments are
-- always passed as a vector and quoted, never interpolated into a shell
-- command line. Added here: an environment entry, captured stderr and a
-- timeout.
local windows = package.config:sub(1, 1) == "\\"
M.windows = windows

local function quote_arg(s)
  return "'" .. s:gsub("'", "'\\''") .. "'"
end

local function quote_windows_arg(s)
  -- ProcessStartInfo.Arguments is parsed again by the target Windows process.
  local quoted, backslashes = { '"' }, 0
  for i = 1, #s do
    local char = s:sub(i, i)
    if char == "\\" then
      backslashes = backslashes + 1
    else
      if char == '"' then
        quoted[#quoted + 1] = string.rep("\\", backslashes * 2 + 1)
      else
        quoted[#quoted + 1] = string.rep("\\", backslashes)
      end
      quoted[#quoted + 1] = char
      backslashes = 0
    end
  end
  quoted[#quoted + 1] = string.rep("\\", backslashes * 2)
  quoted[#quoted + 1] = '"'
  return table.concat(quoted)
end

local function powershell_encode(s)
  local bytes = {}
  for i = 1, #s do bytes[#bytes + 1] = string.char(s:byte(i), 0) end
  bytes = table.concat(bytes)
  local alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
  local encoded = {}
  for i = 1, #bytes, 3 do
    local a, b, c = bytes:byte(i, i + 2)
    local n = a * 65536 + (b or 0) * 256 + (c or 0)
    local x, y, z, w = math.floor(n / 262144) % 64, math.floor(n / 4096) % 64,
      math.floor(n / 64) % 64, n % 64
    encoded[#encoded + 1] = alphabet:sub(x + 1, x + 1)
    encoded[#encoded + 1] = alphabet:sub(y + 1, y + 1)
    encoded[#encoded + 1] = b and alphabet:sub(z + 1, z + 1) or "="
    encoded[#encoded + 1] = c and alphabet:sub(w + 1, w + 1) or "="
  end
  return table.concat(encoded)
end

-- Locate an explicit path as given, or a bare name on absolute PATH entries.
function M.which(name)
  local function is_file(p) return lfs.attributes(p, "mode") == "file" end
  if name:find("[/\\]") then return is_file(name) and name or nil end
  local sep = windows and ";" or ":"
  for dir in ((os.getenv("PATH") or "") .. sep):gmatch("(.-)" .. sep) do
    local absolute = windows and (dir:match("^%a:[/\\]") or dir:match("^[/\\][/\\]"))
      or (not windows and dir:sub(1, 1) == "/")
    if absolute then
      for _, suffix in ipairs(windows and { ".exe", ".cmd", ".bat", "" } or { "" }) do
        local candidate = dir .. "/" .. name .. suffix
        if is_file(candidate) then return candidate end
      end
    end
  end
  return nil
end

local TIMED_OUT = 124

local function run_windows(argv, opts)
  local args = {}
  for i = 2, #argv do args[#args + 1] = quote_windows_arg(argv[i]) end
  local spec = M.json_encode({
    command = argv[1], arguments = table.concat(args, " "),
    output = opts.stdout or "", errput = opts.stderr or "",
    env = opts.env or {}, timeout = math.floor((opts.timeout or 0) * 1000),
  })
  local hex = spec:gsub(".", function(c) return string.format("%02x", c:byte()) end)
  local bootstrap = "$h='" .. hex .. "'"
    .. ";$b=New-Object byte[] ([int]($h.Length/2))"
    .. ";for($i=0;$i -lt $h.Length;$i+=2){$b[$i/2]=[Convert]::ToByte($h.Substring($i,2),16)}"
    .. ";$spec=ConvertFrom-Json ([Text.Encoding]::UTF8.GetString($b))"
    .. ";try{$ErrorActionPreference='Stop'"
    .. ";$psi=New-Object System.Diagnostics.ProcessStartInfo"
    .. ";$psi.FileName=[string]$spec.command;$psi.UseShellExecute=$false"
    .. ";$psi.Arguments=[string]$spec.arguments"
    .. ";foreach($p in $spec.env.PSObject.Properties){$psi.EnvironmentVariables[$p.Name]=[string]$p.Value}"
    .. ";$psi.RedirectStandardInput=$true"
    .. ";$psi.RedirectStandardOutput=$true;$psi.RedirectStandardError=$true"
    .. ";$p=New-Object System.Diagnostics.Process;$p.StartInfo=$psi;[void]$p.Start()"
    .. ";$p.StandardInput.Close()"
    .. ";$o=$p.StandardOutput.BaseStream.CopyToAsync(($out=if($spec.output){[IO.File]::Create($spec.output)}else{[IO.Stream]::Null}))"
    .. ";$e=$p.StandardError.BaseStream.CopyToAsync(($err=if($spec.errput){[IO.File]::Create($spec.errput)}else{[IO.Stream]::Null}))"
    .. ";$t=[int]$spec.timeout;if($t -le 0){$t=-1}"
    .. ";if(-not $p.WaitForExit($t)){$p.Kill();$p.WaitForExit();$o.Wait();$e.Wait();$out.Dispose();$err.Dispose();exit "
    .. TIMED_OUT .. "}"
    .. ";$p.WaitForExit();$o.Wait();$e.Wait();$out.Dispose();$err.Dispose();exit $p.ExitCode}"
    .. "catch{[Console]::Error.WriteLine($_);exit 1}"
  local ok, why, code = os.execute(
    "powershell.exe -NoLogo -NoProfile -NonInteractive -EncodedCommand " .. powershell_encode(bootstrap))
  if ok == true or ok == 0 then return true, 0 end
  return false, tonumber(code) or 1
end

-- Run argv with stdin closed, stdout/stderr redirected to files.
-- opts: stdout (path or nil), stderr (path or nil), env (name -> value),
-- timeout (seconds or nil). Returns ok, exit_status, timed_out.
function M.run(argv, opts)
  opts = opts or {}
  local ok, status
  if windows then
    ok, status = run_windows(argv, opts)
  else
    local env_exe = M.which("env")
    local command = M.which(argv[1])
    if not env_exe or not command then return false, 127, false end
    local parts = { quote_arg(env_exe) }
    for name, value in pairs(opts.env or {}) do parts[#parts + 1] = quote_arg(name .. "=" .. value) end
    local timeout = opts.timeout and M.which("timeout")
    if timeout then
      parts[#parts + 1] = quote_arg(timeout)
      parts[#parts + 1] = "-k"
      parts[#parts + 1] = "5"
      parts[#parts + 1] = tostring(math.floor(opts.timeout))
    end
    parts[#parts + 1] = quote_arg(command)
    for i = 2, #argv do parts[#parts + 1] = quote_arg(argv[i]) end
    parts[#parts + 1] = "</dev/null"
    parts[#parts + 1] = "> " .. quote_arg(opts.stdout or "/dev/null")
    parts[#parts + 1] = "2> " .. quote_arg(opts.stderr or "/dev/null")
    local r, kind, code = os.execute(table.concat(parts, " "))
    if r == true or r == 0 then
      ok, status = true, 0
    elseif math.type(r) == "integer" then
      -- LuaTeX returns the raw wait status: exit code << 8, or the signal.
      ok = false
      status = r % 256 == 0 and r // 256 or 128 + r % 128
    else
      ok, status = false, tonumber(code) or 1
      if kind == "signal" then status = 128 + status end
    end
  end
  local timed_out = opts.timeout ~= nil and (status == TIMED_OUT or status == 137)
  return ok, status, timed_out
end

---------------------------------------------------------------- staging
local function posix_mode_ok(path)
  return windows or lfs.attributes(path, "permissions") == "rwx------"
end

-- True unless group or others can access the file (not checked on Windows).
function M.private_file(path)
  return windows or (lfs.attributes(path, "permissions") or ""):sub(4) == "------"
end

-- A private, per-user directory for downloads handed to the pdfannex CLI.
-- Returns path or nil, message. Refuses symlinks and group/world access.
function M.staging_dir(explicit)
  local dir = explicit
  if not dir or dir == "" then
    local base = os.getenv("TMPDIR") or os.getenv("TEMP") or os.getenv("TMP") or "/tmp"
    local user = (os.getenv("USER") or os.getenv("USERNAME") or "user"):gsub("[^%w_%-]", "_")
    dir = base:gsub("[/\\]+$", "") .. "/pdfannex-paperless-" .. user
  end
  if not lfs.symlinkattributes(dir) then
    if windows then
      lfs.mkdir(dir)
    else
      M.run({ "mkdir", "-m", "700", "--", dir })
    end
  end
  local mode = lfs.symlinkattributes(dir, "mode")
  if mode ~= "directory" then
    return nil, "staging directory is missing or not a plain directory"
  end
  if not posix_mode_ok(dir) then
    return nil, "staging directory is accessible to other users (expected mode 0700)"
  end
  return dir
end

-- Remove regular files older than max_age seconds from the staging directory.
function M.prune(dir, max_age)
  local now = os.time()
  for name in lfs.dir(dir) do
    if name ~= "." and name ~= ".." then
      local path = dir .. "/" .. name
      local attr = lfs.symlinkattributes(path)
      if attr and attr.mode == "file" and now - attr.modification > max_age then
        os.remove(path)
      end
    end
  end
end

local seeded = false
function M.unique_path(dir, stem, ext)
  if not seeded then
    math.randomseed(os.time() + math.floor((os.clock() * 1000000) % 1000000))
    seeded = true
  end
  for _ = 1, 100 do
    local path = string.format("%s/%s-%d-%08x%s", dir, stem, os.time(),
                               math.random(0, 0x7fffffff), ext)
    if not lfs.symlinkattributes(path) then return path end
  end
  return nil
end

return M
