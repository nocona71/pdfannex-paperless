FROM debian:bookworm-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c

RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ca-certificates curl unzip latexmk texlive-latex-extra texlive-fonts-recommended \
    xvfb openbox picom hsetroot mousepad xterm chromium ffmpeg xdotool x11-utils procps \
    fonts-jetbrains-mono python3 \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL -o /tmp/core.zip https://github.com/nocona71/pdfannex/releases/download/pdfannex-v0.16.1/pdfannex.tds.zip \
    && echo '2ff7c5f62d0b2af25598d2f655496667d51a4b026ff448f4b0d750da5add4f68  /tmp/core.zip' | sha256sum -c - \
    && curl -fsSL -o /tmp/adapter.zip https://github.com/nocona71/pdfannex-paperless/releases/download/pdfannex-paperless-v0.6.0/pdfannex-paperless.tds.zip \
    && echo '16f088eb376c78571c1bf7f330405388707521bbb06320172f1cef6405a5dedd  /tmp/adapter.zip' | sha256sum -c - \
    && unzip -q /tmp/core.zip -d /usr/local/share/texmf \
    && unzip -q /tmp/adapter.zip -d /usr/local/share/texmf \
    && mktexlsr /usr/local/share/texmf \
    && ln -s /usr/local/share/texmf/scripts/pdfannex/pdfannex /usr/local/bin/pdfannex \
    && ln -s /usr/local/share/texmf/scripts/pdfannex-paperless/pdfannex-resolver-paperless /usr/local/bin/pdfannex-resolver-paperless \
    && chmod +x /usr/local/share/texmf/scripts/pdfannex/pdfannex /usr/local/share/texmf/scripts/pdfannex-paperless/pdfannex-resolver-paperless \
    && rm /tmp/core.zip /tmp/adapter.zip

RUN curl -fsSL -o /tmp/pdfjs.zip https://github.com/mozilla/pdf.js/releases/download/v6.5.438/pdfjs-6.5.438-dist.zip \
    && echo 'fcbe9ba21d9911843e3502adc178a7f549a524a4055f887bedc942e5490c6ba1  /tmp/pdfjs.zip' | sha256sum -c - \
    && unzip -q /tmp/pdfjs.zip -d /usr/local/share/pdfjs \
    && rm /tmp/pdfjs.zip
COPY desktop/pdf-viewer.css /tmp/pdf-viewer.css
# The viewer's security policy blocks injected styles, so they go into its own style sheet.
RUN cat /tmp/pdf-viewer.css >> /usr/local/share/pdfjs/web/viewer.css \
    && sed -i 's#<applications>#<applications><application class="*"><decor>no</decor></application>#' /etc/xdg/openbox/rc.xml \
    && grep -q '<decor>no</decor>' /etc/xdg/openbox/rc.xml

RUN useradd -m -s /bin/bash demo
COPY desktop/start.sh /usr/local/bin/cadence-desktop
COPY desktop/paperless-relay.py desktop/serve-pdf.py /usr/local/share/demo/
COPY --chown=demo:demo desktop/mousepad.keyfile /home/demo/.config/glib-2.0/settings/keyfile
COPY --chown=demo:demo desktop/gtk.css /home/demo/.config/gtk-3.0/gtk.css
RUN chown -R demo:demo /home/demo
USER demo
ENV HOME=/home/demo DISPLAY=:99 GSETTINGS_BACKEND=keyfile
WORKDIR /home/demo
CMD ["bash", "/usr/local/bin/cadence-desktop"]
