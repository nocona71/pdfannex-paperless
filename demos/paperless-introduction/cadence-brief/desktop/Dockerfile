FROM debian:bookworm-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c

RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ca-certificates curl unzip latexmk texlive-latex-extra texlive-fonts-recommended \
    xvfb openbox mousepad xterm xpdf chromium ffmpeg xdotool x11-utils procps \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL -o /tmp/core.zip https://github.com/nocona71/pdfannex/releases/download/pdfannex-v0.7.5/pdfannex.tds.zip \
    && echo '6db323e28aef7c258be40acaf36bdb2a8ecf88432dbf1f673db7595278b2e71b  /tmp/core.zip' | sha256sum -c - \
    && curl -fsSL -o /tmp/adapter.zip https://github.com/nocona71/pdfannex-paperless/releases/download/pdfannex-paperless-v0.2.0/pdfannex-paperless.tds.zip \
    && echo '7a3ae55d865e9cc874a2f672cc02ae4b6d45175894452cf113bdad11d0af147d  /tmp/adapter.zip' | sha256sum -c - \
    && unzip -q /tmp/core.zip -d /usr/local/share/texmf \
    && unzip -q /tmp/adapter.zip -d /usr/local/share/texmf \
    && mktexlsr /usr/local/share/texmf \
    && ln -s /usr/local/share/texmf/scripts/pdfannex/pdfannex /usr/local/bin/pdfannex \
    && ln -s /usr/local/share/texmf/scripts/pdfannex-paperless/pdfannex-resolver-paperless /usr/local/bin/pdfannex-resolver-paperless \
    && chmod +x /usr/local/share/texmf/scripts/pdfannex/pdfannex /usr/local/share/texmf/scripts/pdfannex-paperless/pdfannex-resolver-paperless \
    && rm /tmp/core.zip /tmp/adapter.zip

ARG TARGETARCH
RUN case "$TARGETARCH" in \
      amd64) arch=x86_64; checksum=53e4659d01b9dd94bb8484b16d4116b49edb79052c515ea385d8ef92f7c5f030 ;; \
      arm64) arch=aarch64; checksum=4e9ba4a17b915bf89277e221adbfa509cfcd6266c089c6829cec360434e58632 ;; \
      *) echo "Unsupported architecture: $TARGETARCH" >&2; exit 1 ;; \
    esac \
    && curl -fsSL -o /tmp/pngx.tar.gz "https://github.com/lukasmalkmus/pngx/releases/download/v0.11.5/pngx-${arch}-unknown-linux-gnu.tar.gz" \
    && echo "$checksum  /tmp/pngx.tar.gz" | sha256sum -c - \
    && tar -xzf /tmp/pngx.tar.gz -C /usr/local/bin pngx \
    && rm /tmp/pngx.tar.gz

RUN useradd -m -s /bin/bash demo
COPY desktop/start.sh /usr/local/bin/cadence-desktop
USER demo
ENV HOME=/home/demo DISPLAY=:99
WORKDIR /home/demo
CMD ["bash", "/usr/local/bin/cadence-desktop"]
