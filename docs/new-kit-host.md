# Set up a new Kit host

How to get from a bare Proxmox host to a Kit container that runs CUDA in Docker, then the Kit server in it. Steps 1 to 6 are the commands that worked for M0-01 on 2026-12-17; step 7 came with M1-02 and is checked on its first run. Every step runs as root on the Proxmox host or inside the Kit container, so Sam does them by hand (see the PRD's "Always ask Sam first").

**What it was tested on:**

- Proxmox VE 9.3.1 with kernel `7.0.14-34-pve`
- NVIDIA TITAN Xp (Pascal, GP102), with Secure Boot off
- NVIDIA driver 580.178.04
- Kit container CT 102, from a Debian 13 template: 8 GB RAM, 2 GB swap, 4 cores, 50 GB disk

> **Use only the 580 branch.** It's the last driver branch that supports Pascal. 580.159 doesn't build on kernels after 7.0.6; 580.178.04 does. Kit's images must be CUDA 12 builds even though `nvidia-smi` reports "CUDA Version: 13.0": that's the newest CUDA the driver supports, not a requirement.

## 1. Check the host

```bash
pveversion; uname -r
lspci -nnk | grep -iA3 nvidia
nvidia-smi 2>/dev/null || echo "no nvidia driver on host"
grep -l hostpci /etc/pve/qemu-server/*.conf 2>/dev/null || echo "no VM has a passed-through PCI device"
mokutil --sb-state
free -h; nproc; pvesm status
```

Go on only if no VM has the GPU passed through. If Secure Boot is on, the driver module has to be signed, and this guide doesn't cover that.

## 2. Install the driver on the host

**2a. Switch off nouveau and install the build tools, then reboot.** The reboot takes every other container down for a minute or two.

```bash
apt update
apt install -y proxmox-default-headers proxmox-headers-$(uname -r) build-essential dkms pkg-config
cat > /etc/modprobe.d/blacklist-nouveau.conf <<'EOF'
blacklist nouveau
options nouveau modeset=0
EOF
update-initramfs -u -k all
reboot
```

**2b. Install the full driver, with its kernel module:**

```bash
lsmod | grep nouveau || echo "nouveau is off"
cd /root
wget https://us.download.nvidia.com/XFree86/Linux-x86_64/580.178.04/NVIDIA-Linux-x86_64-580.178.04.run
sh NVIDIA-Linux-x86_64-580.178.04.run --dkms --kernel-module-type=proprietary
```

- `--kernel-module-type=proprietary` is required: NVIDIA's open kernel module doesn't support Pascal.
- Register with DKMS: **Yes**, so the module is rebuilt when Proxmox updates the kernel. 32-bit libraries: **No**. nvidia-xconfig: **No**.
- **Never use `--no-kernel-modules` on the host.** That form installs only the libraries and belongs inside the container (step 4).

**2c. Check:**

```bash
nvidia-smi
dkms status            # nvidia/580.178.04, <running kernel>: installed
ls -l /dev/nvidia*
```

## 3. Create the GPU devices at every boot

`/dev/nvidia-uvm` only appears once something uses CUDA. The container won't start if a device it's given is missing, so make the host load the modules and create the devices at boot:

```bash
cat > /etc/modules-load.d/nvidia.conf <<'EOF'
nvidia
nvidia_uvm
EOF
cat > /etc/udev/rules.d/70-nvidia.rules <<'EOF'
KERNEL=="nvidia", RUN+="/bin/bash -c '/usr/bin/nvidia-smi -L'"
KERNEL=="nvidia_uvm", RUN+="/bin/bash -c '/usr/bin/nvidia-modprobe -c0 -u'"
EOF
update-initramfs -u -k all
```

## 4. Create the Kit container

Check which bridge the other containers use (`pct config 101 | grep net0`) and change `bridge=` if it isn't `vmbr0`.

```bash
pveam update
TEMPLATE=$(pveam available --section system | awk '/debian-13-standard_.*_amd64/ {print $2}' | sort -V | tail -1)
echo "$TEMPLATE"       # must be one amd64 template name
pveam download local "$TEMPLATE"
pct create 102 "local:vztmpl/$TEMPLATE" \
  --hostname kit --unprivileged 1 --features nesting=1,keyctl=1 \
  --cores 4 --memory 8192 --swap 2048 --rootfs local-lvm:50 \
  --net0 name=eth0,bridge=vmbr0,ip=dhcp --onboot 1 --ostype debian
pct set 102 --dev0 /dev/nvidia0 --dev1 /dev/nvidiactl \
  --dev2 /dev/nvidia-uvm --dev3 /dev/nvidia-uvm-tools
pct start 102
pct enter 102
```

- **Filter the template list for `amd64`.** The list can hold more than one Debian 13 template, and a pattern without the architecture can pick the wrong one or several. Check that `echo "$TEMPLATE"` prints exactly one name ending in `_amd64.tar.zst` before downloading.
- `--devN` shares a device and sets its permissions in an unprivileged container, so no hand-written `lxc.cgroup2` lines are needed. That matters because the `nvidia-uvm` major number (510 here) is assigned at boot and can change.

**Inside CT 102, install the driver's libraries only.** The version must match the host's exactly:

```bash
apt update && apt install -y wget curl gpg ca-certificates
wget https://us.download.nvidia.com/XFree86/Linux-x86_64/580.178.04/NVIDIA-Linux-x86_64-580.178.04.run
sh NVIDIA-Linux-x86_64-580.178.04.run --no-kernel-modules
nvidia-smi
```

The container uses the host's kernel module; it must never build or load its own. 32-bit libraries: **No**. nvidia-xconfig: **No**.

## 5. Docker and the NVIDIA container toolkit (inside CT 102)

```bash
apt install -y docker.io
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
  | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#' \
  > /etc/apt/sources.list.d/nvidia-container-toolkit.list
apt update && apt install -y nvidia-container-toolkit
nvidia-ctk config --set nvidia-container-cli.no-cgroups --in-place
nvidia-ctk runtime configure --runtime=docker
systemctl restart docker
docker run --rm --gpus all nvidia/cuda:12.9.1-base-ubuntu24.04 nvidia-smi
```

`no-cgroups` is required: an unprivileged container can't set device permissions itself, and step 4's `--devN` lines already let the GPU in.

**Done when** the `docker run` prints the same `nvidia-smi` table as the host (M0-01's check).

## 6. Reboot test

Reboot the host, then, without touching anything else:

```bash
pct status 102                 # running (onboot)
pct exec 102 -- docker run --rm --gpus all nvidia/cuda:12.9.1-base-ubuntu24.04 nvidia-smi
```

This proves step 3 works: the devices exist before CT 102 starts, and the GPU reaches Docker with no manual steps. It passed on 2026-12-17.

## 7. Run the Kit server

All in CT 102 (`pct enter 102`). The server runs in Docker with the GPU; history, the budget counter and the Whisper weights live in Docker volumes, so rebuilding the image keeps them.

**7a. Get the code and the settings:**

```bash
apt install -y git docker-compose openssh-client
git clone https://github.com/sja6039/kit-1.git /opt/kit-1
cd /opt/kit-1
scp sam@192.168.5.60:projects/kit-1/.env .env   # from the dev container; it holds the API key
chmod 600 .env
sed -i 's|^KIT_WHISPER_MODEL=[^#]*|KIT_WHISPER_MODEL=large-v3   |' .env
```

`.env` is the only place the API key lives in this container. `compose.yaml` points the data and model folders at the volumes whatever `.env` says.

**7b. Build and start** (the first build pulls a CUDA 12 image of about 4 GB; the first start downloads Whisper large-v3, about 3 GB):

```bash
docker compose up -d --build
docker compose logs -f kit-server     # Ctrl+C once it says "Uvicorn running"
```

The log must show `device=cuda`. `device=cpu` means Docker didn't get the GPU: re-check step 5.

**7c. Check that Kit hears on the GPU**, with the generated test clip from the repo (one real Claude call, about $0.03):

```bash
TOKEN=$(sed -n 's/^KIT_CLIENT_TOKEN=\([A-Za-z0-9_-]*\).*/\1/p' .env)
curl -s -H "Authorization: Bearer $TOKEN" -F session_id=gpu-check \
  -F "audio=@server/tests/speech/fixtures/question.wav;type=audio/wav" http://localhost:8700/ask
unset TOKEN
docker compose logs kit-server | grep -E "loading Whisper|Whisper ready|transcribed"
```

**Done when** the reply's `transcript` is "Kit, what's the resistor value for a red LED on 5 volts?" and the `transcribed` log line shows the time Whisper took.

**7d. Point the desktop app at CT 102:** in the app, **SETTINGS**, then the Kit container's address (`hostname -I` in CT 102) and the same token. Stop the server on the dev container.

**Updating the server later:**

```bash
cd /opt/kit-1 && git pull && docker compose up -d --build
```

## Updating the driver later

The host and the container must run the same driver version. To change it, install the new version on the host (step 2b), reboot, then run the `--no-kernel-modules` installer of the same version inside CT 102 (step 4) and repeat the reboot test. Stay on the 580 branch.
