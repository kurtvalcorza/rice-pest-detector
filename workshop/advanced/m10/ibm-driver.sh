#!/bin/bash
# Installs the NVIDIA driver on a new Ubuntu 24.04 machine at IBM Cloud (Module 10). Takes several minutes.
set -e
export DEBIAN_FRONTEND=noninteractive
cloud-init status --wait > /dev/null || true
V=580-server
A="apt-get -q -o DPkg::Lock::Timeout=300"
sudo $A update
sudo -E $A install -y --no-install-recommends gcc make "linux-headers-$(uname -r)" nvidia-dkms-$V-open \
  nvidia-kernel-common-$V nvidia-utils-$V libnvidia-compute-$V nvidia-modprobe
sudo modprobe nvidia
sudo modprobe nvidia-uvm
sudo nvidia-modprobe -u -c=0
nvidia-smi
