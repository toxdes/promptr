FROM debian:trixie AS builder

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential gcc make pkg-config python3 curl ca-certificates \
    libgtk-4-dev libgtksourceview-5-dev libgtk4-layer-shell-dev \
    libcurl4-openssl-dev libjson-glib-dev libsecret-1-dev \
    && update-ca-certificates \
    && rm -rf /var/lib/apt/lists/*

ARG TARGETARCH
ARG VERSION
ARG GIT_SHA=unknown
ARG BUILD=release
ENV TARGETARCH=${TARGETARCH}
ENV BUILD=${BUILD}

COPY . /src
WORKDIR /src

RUN make clean && make BUILD=${BUILD} PREFIX=/usr && make BUILD=${BUILD} PREFIX=/usr providers
RUN install -Dm755 promptr /package/usr/bin/promptr \
    && install -Dm755 providers/promptr-opencode/promptr-opencode \
       /package/usr/lib/promptr/plugins/opencode/promptr-opencode \
    && install -Dm644 providers/promptr-opencode/plugin.json \
       /package/usr/lib/promptr/plugins/opencode/plugin.json \
    && install -Dm755 providers/promptr-openrouter/promptr-openrouter \
       /package/usr/lib/promptr/plugins/openrouter/promptr-openrouter \
    && install -Dm644 providers/promptr-openrouter/plugin.json \
       /package/usr/lib/promptr/plugins/openrouter/plugin.json \
    && install -Dm644 data/promptr.svg \
       /package/usr/share/icons/hicolor/scalable/apps/promptr.svg \
    && install -Dm644 com.toxdes.promptr.desktop \
       /package/usr/share/applications/com.toxdes.promptr.desktop \
    && strip --strip-unneeded /package/usr/bin/promptr \
       /package/usr/lib/promptr/plugins/opencode/promptr-opencode \
       /package/usr/lib/promptr/plugins/openrouter/promptr-openrouter

FROM scratch AS promptr
COPY --from=builder /package/ /

FROM builder AS appimage-build
RUN apt-get update && apt-get install -y --no-install-recommends \
    squashfs-tools libglib2.0-bin \
    && rm -rf /var/lib/apt/lists/* \
    && curl -fsSL --retry 3 -o /usr/local/share/appimage-runtime \
       "https://github.com/AppImage/AppImageKit/releases/download/continuous/runtime-$(uname -m)" \
    && chmod +x /usr/local/share/appimage-runtime
COPY --from=promptr / /build/
COPY --from=yesb / /yesb/
RUN python3 /yesb/appimage.py

FROM scratch AS appimage
COPY --from=appimage-build /output/ /
