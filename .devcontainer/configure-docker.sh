#!/bin/sh
set -e

docker_gid=$(stat -c %g /var/run/docker.sock)
docker_group=$(getent group "$docker_gid" | cut -d: -f1)

if [ -z "$docker_group" ]; then
    groupmod -g "$docker_gid" docker
    docker_group=docker
fi

usermod -aG "$docker_group" vscode
chmod 666 /var/run/docker.sock
chown -R vscode:vscode /home/vscode/.config/gh /home/vscode/.ssh
chmod 700 /home/vscode/.config/gh /home/vscode/.ssh
