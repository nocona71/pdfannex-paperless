module = "pdfannex-paperless"
sourcefiledir = "."
docfiledir = "ctan"
textfiledir = "ctan"
testfiledir = "testfiles/l3build"

sourcefiles = {
  "pdfannex-paperless.sty",
  "pdfannex-resolver-paperless",
  "pdfannex-paperless-lib.lua"
}
installfiles = { "pdfannex-paperless.sty" }
scriptfiles = { "pdfannex-resolver-paperless", "pdfannex-paperless-lib.lua" }
exefiles = { "pdfannex-resolver-paperless" }
typesetfiles = { "pdfannex-paperless-doc.tex" }
scriptmanfiles = { "pdfannex-resolver-paperless.1" }
textfiles = { "README.md", "LICENSE" }
