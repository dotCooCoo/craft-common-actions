#!/bin/sh
# Runs as root in the FreeBSD guest: installs the package and the tools, then starts session.sh as
# an ordinary user. The argument is the command to start.
set -eu
export PATH=/sbin:/bin:/usr/sbin:/usr/bin:/usr/local/sbin:/usr/local/bin
command=$1
work=/var/tmp/gui-check
freebsd-version -u
echo "== Install the package"
pkg install -y "$work/app.pkg" </dev/null
pkg info -l "$(pkg query -F "$work/app.pkg" %n)" | head -n 40
echo "== Install the X server and the tools"
pkg install -y xorg-vfbserver xwininfo scrot </dev/null
echo "== Vulkan drivers"
ls -l /usr/local/share/vulkan/icd.d || true
pw useradd craft-gui -m -s /bin/sh
# The X server's socket folder, which only root may create with the sticky bit.
mkdir -p /tmp/.X11-unix
chmod 1777 /tmp/.X11-unix
chown -R craft-gui "$work/out"
chmod 755 "$work"
chmod 644 "$work/session.sh"
su -l craft-gui -c "sh $work/session.sh $command $work/out" </dev/null
