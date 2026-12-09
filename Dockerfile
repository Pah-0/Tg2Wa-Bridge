# Base Image 
FROM fedora:44

# 1. Setup home directory, non interactive shell and timezone
RUN mkdir -p /bot /one && chmod 777 /bot
WORKDIR /bot
ENV DEBIAN_FRONTEND=noninteractive
ENV TZ=Africa/Lagos
ENV TERM=xterm

# 2. Install Dependencies
RUN dnf -qq -y update && dnf -qq -y install git bash xz wget curl python3-pip ImageMagick-devel psmisc procps-ng unzip && dnf -qq -y install gcc python3-devel && python3 -m pip install --upgrade pip setuptools

# 3. Install latest ffmpeg && other dependencies 
RUN arch=$(arch | sed s/aarch64/arm64/ | sed s/x86_64/64/) && \
    wget -q https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-n9.0-latest-linux${arch}-gpl-9.0.tar.xz && tar -xvf *xz && cp *9.0/bin/* /usr/bin && rm -rf *xz && rm -rf *9.0

# No libwebp tools: sticker EXIF goes through wwebp-rs set-exif
# (neonize), and encoding via wwebp-rs/ffmpeg — webpmux/img2webp
# are no longer used by the bridge.

RUN arch=$(arch | sed s/aarch64/arm64/ | sed s/x86_64/amd64/) && \
    wget -q https://github.com/ed-asriyan/lottie-converter/releases/download/v1.2.0/lottie-converter.linux.${arch}.zip && unzip *zip && chmod +x bin/* && rm -rf *zip


# 4. Copy files from repo to home directory
COPY . .

# 5. Install python3 requirements
RUN pip3 install --no-cache-dir -r requirements.txt

# 6. cleanup
RUN dnf -qq -y history undo last && dnf clean all

# 7. Start bot
CMD ["bash","run.sh"]
