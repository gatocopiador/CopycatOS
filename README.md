# CopycatOS
A lightweight, open-source operating system built from scratch / based on [bare-metal + C + assembly].

## about
It is an operating system focused on home use. It employs its own language, called BadC—a
blend of C and assembly—and uses a custom bootloader known as the "Copycat bootloader," which differs from the GRUB bootloader found in conventional Linux-based operating systems. It features its own kernel,
a full command-line interface (CLI), and even includes a "Red Screen of Death."

## features

* **Architecture:** x86_64 RISC-V32 RISC-V64 and AMD64
* **License:** MIT License
* **Status:** Active development
* **multitasking:** 4 tasks for second
## download
You can download the latest bootable ISO image from the https://github.com/gatocopiador/CopycatOS/releases/tag/copycat-desktop-os

## How to Run (QEMU / VirtualBox)
To test the system in QEMU, run:
```bash
qemu-system-x86_64 -cdrom CopycatOS.iso
```
## License
This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
