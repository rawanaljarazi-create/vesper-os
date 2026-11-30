#!/bin/busybox sh
# VesperOS live initramfs init — mount ISO squashfs + overlay, then switch_root

rescue() {
	echo
	echo "VesperOS initramfs: $*"
	echo "Dropping to an emergency shell.  Devices:"
	ls -l /dev/sr* /dev/vd* /dev/sd* /dev/nvme* 2>/dev/null || true
	exec /bin/busybox sh
}

# Install applets only into /bin so we don't overwrite /sbin/modprobe (kmod)
if [ -x /bin/busybox ]; then
	/bin/busybox --install -s /bin 2>/dev/null || /bin/busybox --install -s
fi
export PATH=/sbin:/bin


mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
mkdir -p /dev/pts /dev/shm
mount -t devpts devpts /dev/pts 2>/dev/null || true

# Load the modules needed to see the live media (ignore failures)
# Defined as a function after busybox install; invoked below once PATH is set.
_VESPER_MODS="unix crc32c crc16 crc32_generic loop squashfs overlay isofs nls_cp437 nls_iso8859_1 scsi_mod scsi_common sd_mod sr_mod cdrom sg libata ata_piix ata_generic ahci pata_acpi nvme nvme_core virtio virtio_ring virtio_pci virtio_pci_legacy_dev virtio_pci_modern_dev virtio_blk virtio_scsi virtio_net virtio_console xhci_pci xhci_hcd ehci_hcd ehci_pci uhci_hcd ohci_hcd ohci_pci usbcore usb_common usb_storage uas hid hid_generic usbhid mmc_core mmc_block sdhci sdhci_pci"

if command -v mdev >/dev/null 2>&1; then
	mdev -s 2>/dev/null || true
fi

# If kmod/modprobe is present, use it; otherwise insmod the CD/virtio stack by hand
load_one() {
	mod="$1"
	if command -v modprobe >/dev/null 2>&1; then
		modprobe "$mod" 2>/dev/null && return 0
	fi
	# Fallback: search and insmod the .ko.gz directly
	ko=$(find /lib/modules/"$(uname -r)" -name "${mod}.ko*" 2>/dev/null | head -n1)
	if [ -n "$ko" ] && command -v insmod >/dev/null 2>&1; then
		insmod "$ko" 2>/dev/null && return 0
	fi
	return 1
}

echo "VesperOS: loading storage modules..."
for m in $_VESPER_MODS; do
	load_one "$m" || true
done
if command -v lsmod >/dev/null 2>&1; then
	lsmod 2>/dev/null | head -n 20 || true
fi
echo "VesperOS: block devices:"
ls -l /dev/sr* /dev/vd* /dev/sd* /dev/nvme* /dev/hd* /dev/loop* 2>/dev/null || ls /dev 2>/dev/null | head

echo "VesperOS: looking for live media..."

mkdir -p /iso
found=""
i=0
while [ "$i" -lt 30 ]; do
	# Refresh device nodes each pass
	if command -v mdev >/dev/null 2>&1; then
		mdev -s 2>/dev/null || true
	fi
	for dev in /dev/sr0 /dev/sr1 /dev/cdrom \
		/dev/vda /dev/vda1 /dev/vdb /dev/vdb1 \
		/dev/sda /dev/sda1 /dev/sdb /dev/sdb1 \
		/dev/nvme0n1 /dev/nvme0n1p1 /dev/nvme1n1p1 \
		/dev/hda /dev/hdb; do
		[ -e "$dev" ] || continue
		if mount -o ro -t iso9660 "$dev" /iso 2>/dev/null || mount -o ro "$dev" /iso 2>/dev/null; then
			if [ -f /iso/live/rootfs.squashfs ]; then
				found=$dev
				break 2
			fi
			umount /iso 2>/dev/null || true
		fi
	done
	# Sweep remaining block devices
	for dev in /dev/sd* /dev/vd* /dev/hd* /dev/sr* /dev/nvme*n*; do
		[ -e "$dev" ] || continue
		mount -o ro -t iso9660 "$dev" /iso 2>/dev/null || continue
		if [ -f /iso/live/rootfs.squashfs ]; then
			found=$dev
			break 2
		fi
		umount /iso 2>/dev/null || true
	done
	echo "VesperOS: waiting for live media... ($i)"
	i=$((i + 1))
	sleep 1
done

[ -n "$found" ] || rescue "could not find live/rootfs.squashfs on any ISO/block device"
echo "VesperOS: live media on $found"

mkdir -p /newroot /newroot/.live/squash /newroot/.live/overlay /newroot/media/vesper-iso

mount -t squashfs -o ro,loop /iso/live/rootfs.squashfs /newroot/.live/squash \
	|| rescue "failed to mount live/rootfs.squashfs"

mount -t tmpfs -o mode=0755,size=90% tmpfs /newroot/.live/overlay \
	|| rescue "failed to mount overlay tmpfs"
mkdir -p /newroot/.live/overlay/upper /newroot/.live/overlay/work

mount -t overlay overlay \
	-o lowerdir=/newroot/.live/squash,upperdir=/newroot/.live/overlay/upper,workdir=/newroot/.live/overlay/work \
	/newroot \
	|| rescue "failed to mount overlay root"

# Re-create live mount points inside the already-overlaid root and move them
mkdir -p /newroot/.live/squash /newroot/.live/overlay /newroot/media/vesper-iso
# The squash and overlay tmpfs were mounted on paths that overlay now hides.
# Keep the ISO reachable; squash/tmpfs stay mounted (overlay holds refs).
mount --move /iso /newroot/media/vesper-iso 2>/dev/null || mount --bind /iso /newroot/media/vesper-iso

mkdir -p /newroot/dev /newroot/proc /newroot/sys /newroot/run
mount --move /proc /newroot/proc
mount --move /sys /newroot/sys
mount --move /dev /newroot/dev
mount -t tmpfs -o mode=0755 tmpfs /newroot/run
mkdir -p /newroot/run/vesper
echo live > /newroot/run/vesper-live

# switch_root is busybox's
if command -v switch_root >/dev/null 2>&1; then
	exec switch_root /newroot /sbin/init
fi
exec /bin/busybox switch_root /newroot /sbin/init
