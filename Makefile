KERNEL_VERSION := 6.9.2

all: build/initramfs build/vmlinux target/debug/vmm

target/debug/vmm: FORCE
	cargo build --bin vmm
	codesign --force --entitlements=entitlements.plist -s - $@

build/initramfs: FORCE
	docker build \
		--progress=plain \
		--target=out-initramfs \
		--output=type=local,dest=build/ \
		--file=hack/initramfs/Dockerfile.debian \
		hack/initramfs

build/vmlinux: FORCE
	docker build \
		--progress=plain \
		--target=out-vmlinux \
		--build-arg=KERNEL_VERSION=${KERNEL_VERSION} \
		--output=type=local,dest=build/ \
		hack/linux

build/rootfs: FORCE
	docker build \
		--progress=plain \
		--target=out-rootfs \
		--output=type=local,dest=build/rootfs \
		--file=hack/initramfs/Dockerfile.debian \
		hack/initramfs

menuconfig:
	./hack/linux/make.sh make menuconfig

FORCE:
