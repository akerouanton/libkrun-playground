use std::env;
use std::os::fd::AsRawFd;
use std::path::PathBuf;
use std::ffi::CString;
use std::process::{Command, Stdio};
use std::thread::sleep;
use std::time::Duration;
use std::fs;

use krun_sys::*;
use sysinfo::{Pid, System};

const VMLINUX: &str = "build/vmlinux";
const INITRAMFS: &str = "build/initramfs";
const ROOTFS: &str = "build/rootfs";
const GVPROXY_PATH: &str = "/tmp/gvisor.sock";

const GVPROXY_LOGFILE: &str = "gvproxy.log";
const GVPROXY_PIDFILE: &str = "gvproxy.pid";
const KRUN_LOGFILE: &str = "krun.log";

fn main() {
    let cwd = env::current_dir().expect("invalid cwd");
    let kernel = cwd.join(VMLINUX);
    if !kernel.exists() {
        panic!("{} doesn't exist", kernel.to_string_lossy());
    }

    let initramfs = cwd.join(INITRAMFS);
    if !initramfs.exists() {
        panic!("{} doesn't exist", initramfs.to_string_lossy());
    }

    let rootfs = cwd.join(ROOTFS);
    if !rootfs.exists() {
        panic!("{} doesn't exist", rootfs.to_string_lossy());
    }

    let krun_log = fs::File::create(KRUN_LOGFILE).unwrap();

    // Start gvproxy and wait a second to ensure it created its UNIX socket.
    start_gvproxy();
    sleep(Duration::from_secs(1));

    unsafe { krun_init_log(krun_log.as_raw_fd(), KRUN_LOG_LEVEL_INFO, KRUN_LOG_STYLE_NEVER, 0) };
    let ctx = unsafe { create_vm(rootfs, kernel, initramfs, vec![]) };

    println!("Launching krun_start_enter...");
    unsafe { krun_start_enter(ctx) };

    // Nothing can run after krun_start_enter — it only returns if it fails to start.
}

fn start_gvproxy() {
    // Check if gvproxy.pid exists and kill running gvisor if needed
    if let Ok(pid_str) = fs::read_to_string(GVPROXY_PIDFILE) {
        if let Ok(pid_num) = pid_str.trim().parse::<usize>() {
            if let Some(process) = System::new().process(Pid::from(pid_num)) {
                process.kill_and_wait().unwrap();
            }
        }
    }

    let gvproxy_log = fs::File::create(GVPROXY_LOGFILE).unwrap();
    let mut vfkit_uri = "unixgram://".to_owned();
    vfkit_uri.push_str(GVPROXY_PATH);

    let gvproxy = Command::new("gvproxy")
        .args(["-debug", "-listen", "unix:///tmp/gvproxy-api.sock", "-listen-vfkit", &*vfkit_uri])
        .stdin(Stdio::null())
        .stdout(gvproxy_log.try_clone().unwrap())
        .stderr(gvproxy_log.try_clone().unwrap())
        .spawn()
        .unwrap();

    fs::write(GVPROXY_PIDFILE, gvproxy.id().to_string()).unwrap();
}

unsafe fn create_vm(rootfs: PathBuf, kernel: PathBuf, initramfs: PathBuf, cmdline: Vec<String>) -> u32 {
    unsafe {
        let ctx: i32 = krun_create_ctx();

        let ret = krun_set_vm_config(ctx as u32, 1, 8192);
        if ret != 0 {
            panic!("krun_set_vm_config failed: {}", ret);
        }

        let c_rootfs = CString::new(rootfs.to_string_lossy().as_bytes()).unwrap();
        let ret = krun_set_root(ctx as u32, c_rootfs.as_ptr());
        if ret != 0 {
            panic!("krun_set_root failed: {}", ret);
        }

        let mut cmdline = cmdline.to_vec();
        cmdline.push("console=hvc0".to_string());

        let c_kernel = CString::new(kernel.to_str().unwrap()).unwrap();
        let c_initramfs = CString::new(initramfs.to_str().unwrap()).unwrap();
        let c_cmdline = CString::new(cmdline.join(" ")).unwrap();
        let ret = krun_set_kernel(ctx as u32,
            c_kernel.as_ptr(),
            KRUN_KERNEL_FORMAT_RAW,
            c_initramfs.as_ptr(),
            c_cmdline.as_ptr(),
        );
        if ret != 0 {
            panic!("krun_set_kernel failed: {}", ret);
        }

        let c_gvproxy_path = CString::new(GVPROXY_PATH).unwrap();
        let mut mac_addr: [u8; 6] = [0xfa, 0x43, 0x25, 0x5d, 0x6f, 0xb4];
        let ret = krun_add_net_unixgram(
            ctx as u32,
            c_gvproxy_path.as_ptr() as *mut i8,
            -1,
            mac_addr.as_mut_ptr(),
            0,
            0,
        );
        if ret != 0 {
            panic!("krunt_set_gvproxy_path failed: {}", ret);
        }

        ctx as u32
    }
}
