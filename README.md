# Tg2Wa-Bridge 
## A Whatsapp, Telegram Bridge 

### Environmental Variables

___(For local/vps deployment rename [.env.sample](.env.sample) to .env and edit with your variable)___.
The sample also contains a brief explanation of what each environmental variable does.


### Deployment:
**With Docker:**
- Install Docker
   - `apt install docker.io -y` _(Debian based systems)_
   - `dnf install docker -y` _(Fedora) (Replace with yum for Centos & other Red hat distros)_
- Clone repository to your preferred location 
- Ensure you are in the proper directory with Dockerfile and .env file present
- Run:
   - `docker build . -t tg2wa`
   - `docker run --name wa_bridge tg2wa`

**Without Docker:**
- Clone repository to your preferred location 
- Install the required dependencies, check the [Dockerfile](Dockerfile) for inspiration.
    - python3.(10 ~ 13), ffmpeg are required
    - Install additional python dependencies with `pip3 install requirements.txt` (Possibly after setting up a venv)
    - Install additional dependencies for sticker conversion to work properly:
        - Download the archive matching your host cpu architecture & platform from [here](https://github.com/ed-asriyan/lottie-converter/releases/).
        (unzip in the same directory this project was cloned to)
        - No libwebp tools needed: sticker encoding and EXIF embedding are handled by the wwebp-rs binary that neonize downloads automatically (checksum-verified) on first sticker use, with FFmpeg (above) as fallback.
- Fill the env file.
- Run:
  - `bash run.sh` _To start bot normally_
  - `bash srun.sh` _To start bot silently_


### Commands:
- WA:
    ```
    manage - [Owner] List Manage commands
    tools - [Owner] List tools commands
    update - [Owner] Pull latest update and restart (supports -pr testing)
    restart - [Owner] Restart bot
    ping - Check if bot is alive
    bash - [Dev.] Run bash commands
    eval - [Dev.] Evaluate python commands
    ```
- TG:
    ```
    ping - Check if bot is alive
    bash - [Dev.] Run bash commands
    eval - [Dev.] Evaluate python commands
    ```
### Features:
- Bridges a Whatsapp group with a telegram group
- Subscribe Whatsapp group(s) to a telegram channel.
- Support for edits, deletion and reactions between bridged and subscribed chats.
- Convert a telegram sticker set to Whatsapp sticker pack
- Self-update with pull-request testing (`update -pr <number>`; automatically reverts to the main code if the bot crashes while testing)
- Subscribe to a subreddit:
    - Follow the instructions [here](https://github.com/reddit-archive/reddit/wiki/OAuth2-Quick-Start-Example)
    - Then fill in your CLIENT_ID, SECRET & Reddit Username in the .env (Check the [.env.sample](.env.sample) for the appropriate field names)
