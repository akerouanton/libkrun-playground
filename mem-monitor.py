#!/usr/bin/env python3
"""
Memory Monitor for macOS
Monitors the physical memory footprint of a process and generates a plot.
"""

import sys
import time
import signal
import argparse
from datetime import datetime
import psutil
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import ctypes
import ctypes.util


libc = ctypes.CDLL(ctypes.util.find_library("c"))

TASK_VM_INFO = 22
TASK_VM_INFO_COUNT = 38  # may vary by macOS version


class TaskVMInfo(ctypes.Structure):
    _fields_ = [
        ("virtual_size", ctypes.c_uint64),
        ("resident_size", ctypes.c_uint64),
        ("resident_size_peak", ctypes.c_uint64),
        ("device", ctypes.c_uint64),
        ("device_peak", ctypes.c_uint64),
        ("internal", ctypes.c_uint64),
        ("internal_peak", ctypes.c_uint64),
        ("external", ctypes.c_uint64),
        ("external_peak", ctypes.c_uint64),
        ("reusable", ctypes.c_uint64),
        ("reusable_peak", ctypes.c_uint64),
        ("purgeable_volatile_pmap", ctypes.c_uint64),
        ("compressed", ctypes.c_uint64),
        ("compressed_peak", ctypes.c_uint64),
        ("compressed_lifetime", ctypes.c_uint64),
        ("phys_footprint", ctypes.c_uint64),
    ]


class MemoryMonitor:
    def __init__(self, pid):
        self.pid = pid
        self.timestamps = []
        self.memory_footprints = []
        self.running = True
        self.marked_timestamp = None
        self.sigint_count = 0

        # Verify process exists
        try:
            self.process = psutil.Process(pid)
        except psutil.NoSuchProcess:
            print(f"Error: Process with PID {pid} does not exist", file=sys.stderr)
            sys.exit(1)

    def signal_handler(self, signum, frame):
        """Handle SIGINT (Ctrl+C) - first press marks timestamp, second press stops monitoring."""
        self.sigint_count += 1

        # if self.sigint_count == 1:
        #     self.marked_timestamp = datetime.now()
        #     print(f"\n\n[MARKED] Timestamp recorded: {self.marked_timestamp.strftime('%H:%M:%S')}")
        #     print("Press Ctrl+C again to stop monitoring and generate plot\n")
        # else:
        print("\n\nReceived SIGINT, stopping monitoring...")
        self.running = False

    def get_physical_footprint(self):
        """
        Get the physical memory footprint of the process in bytes.
        On macOS, this uses psutil which accesses the Mach task_info APIs.
        """
        try:
            info = TaskVMInfo()
            count = ctypes.c_uint(ctypes.sizeof(info) // ctypes.sizeof(ctypes.c_int))
            task = libc.mach_task_self_

            kr = libc.task_info(task, TASK_VM_INFO, ctypes.byref(info), ctypes.byref(count))
            if kr != 0:
                raise OSError(f"task_info failed: {kr}")

            return info.phys_footprint
        except psutil.NoSuchProcess:
            print(f"\nError: Process {self.pid} no longer exists", file=sys.stderr)
            self.running = False
            return None
        except psutil.AccessDenied:
            print(f"\nError: Access denied to process {self.pid}", file=sys.stderr)
            self.running = False
            return None

    def format_bytes(self, bytes_value):
        """Format bytes into human-readable format."""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if bytes_value < 1024.0:
                return f"{bytes_value:.2f} {unit}"
            bytes_value /= 1024.0
        return f"{bytes_value:.2f} TB"

    def monitor(self):
        """Main monitoring loop."""
        # Set up signal handler for SIGINT
        signal.signal(signal.SIGINT, self.signal_handler)

        print(f"Monitoring physical memory footprint for PID {self.pid}")
        print(f"Process: {self.process.name()}")
        print("Press Ctrl+C once to mark a timestamp, twice to stop monitoring and generate plot\n")
        print(f"{'Timestamp':<20} {'Physical Footprint':<20}")
        print("-" * 40)

        while self.running:
            footprint = self.get_physical_footprint()

            if footprint is None:
                break

            timestamp = datetime.now()
            self.timestamps.append(timestamp)
            self.memory_footprints.append(footprint)

            # Print to stdout
            time_str = timestamp.strftime("%H:%M:%S")
            print(f"{time_str:<20} {self.format_bytes(footprint):<20}")

            # Sleep for 1 second
            time.sleep(1)

    def generate_plot(self):
        """Generate a plot of memory footprint over time."""
        if len(self.timestamps) < 2:
            print("\nNot enough data points to generate a plot")
            return

        print(f"\nGenerating plot with {len(self.timestamps)} data points...")

        # Convert bytes to MB for better readability
        memory_mb = [m / (1024 * 1024) for m in self.memory_footprints]

        # Create the plot
        plt.figure(figsize=(12, 6))
        plt.plot(self.timestamps, memory_mb, linewidth=2, color='#2E86AB')

        # Add vertical red line at marked timestamp if it exists
        if self.marked_timestamp:
            plt.axvline(x=self.marked_timestamp, color='red', linestyle='--', linewidth=2, label='Marked')
            plt.legend(loc='upper right')

        # Format the plot
        plt.xlabel('Time', fontsize=12)
        plt.ylabel('Physical Memory Footprint (MB)', fontsize=12)
        plt.title(f'Memory Footprint for PID {self.pid} - {self.process.name()}', fontsize=14, fontweight='bold')
        plt.grid(True, alpha=0.3)

        # Format x-axis to show time nicely
        ax = plt.gca()
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M:%S'))
        plt.xticks(rotation=45)

        # Add statistics as text
        min_mem = min(memory_mb)
        max_mem = max(memory_mb)
        avg_mem = sum(memory_mb) / len(memory_mb)

        stats_text = f'Min: {min_mem:.2f} MB\nMax: {max_mem:.2f} MB\nAvg: {avg_mem:.2f} MB'
        plt.text(0.02, 0.98, stats_text, transform=ax.transAxes,
                verticalalignment='top', bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5),
                fontsize=10)

        plt.tight_layout()

        # Save the plot
        output_file = f'mem-monitor-{self.process.name()}-{datetime.now().strftime("%Y%m%d-%H%M%S")}-{self.pid}.png'
        plt.savefig(output_file, dpi=150)
        print(f"Plot saved to: {output_file}")

        # Show statistics
        print(f"\nStatistics:")
        print(f"  Minimum: {self.format_bytes(min(self.memory_footprints))}")
        print(f"  Maximum: {self.format_bytes(max(self.memory_footprints))}")
        print(f"  Average: {self.format_bytes(sum(self.memory_footprints) / len(self.memory_footprints))}")
        print(f"  Duration: {(self.timestamps[-1] - self.timestamps[0]).total_seconds():.1f} seconds")

        if self.marked_timestamp:
            print(f"  Marked timestamp: {self.marked_timestamp.strftime('%H:%M:%S')}")


def main():
    parser = argparse.ArgumentParser(
        description='Monitor physical memory footprint of a process on macOS'
    )
    parser.add_argument('pid', type=int, help='Process ID to monitor')

    args = parser.parse_args()

    monitor = MemoryMonitor(args.pid)
    monitor.monitor()
    monitor.generate_plot()


if __name__ == '__main__':
    main()
