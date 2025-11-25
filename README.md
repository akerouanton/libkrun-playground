# libkrun-playground

## Using your own libkrun build

Build libkrun with blk and net features:

```
# From a local fork of libkrun
$ make BLK=1 NET=1 
```

Ensure that `libkrun.1.dylib` is a symlink:

```
# From a local fork of libkrun
$ ln -s $(realpath)/target/release/libkrun.dylib $(realpath)/target/release/libkrun.1.dylib
```

Then, start the vmm binary:

```
$ export LIBRARY_PATH=<path-to-libkrun-fork>/target/release
$ make; ./target/debug/vmm
```
