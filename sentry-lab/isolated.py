"""Linux-only child process for offline ONNX inference. No listening or outbound sockets."""
import ctypes as c
import errno
import json
import sys

def offline():
    lib = c.CDLL('libseccomp.so.2')
    lib.seccomp_init.restype=c.c_void_p
    lib.seccomp_rule_add.argtypes=(c.c_void_p,c.c_uint32,c.c_int,c.c_uint)
    lib.seccomp_load.argtypes=[c.c_void_p]
    lib.seccomp_release.argtypes=[c.c_void_p]
    ctx=lib.seccomp_init(0x7fff0000)  # SCMP_ACT_ALLOW
    if not ctx:
        raise RuntimeError('No seccomp')
    for name in (b'socket',b'connect',b'bind',b'listen',b'sendto',b'sendmsg',b'sendmmsg',b'io_uring_setup'):
        nr=lib.seccomp_syscall_resolve_name(name)
        if nr<0 or lib.seccomp_rule_add(ctx,0x50000|errno.EPERM,nr,0):
            raise RuntimeError('Cannot restrict sockets')
    if lib.seccomp_load(ctx):
        raise RuntimeError('Cannot isolate model worker')
    lib.seccomp_release(ctx)

if __name__=='__main__':
    offline()
    from networks import Mini,Qwen
    models={'mini':Mini(sys.argv[1])}
    if '--mini-only' not in sys.argv:
        models['qwen']=Qwen(sys.argv[1])
    print(json.dumps(list(models)),flush=True)
    for line in sys.stdin:
        k,q=json.loads(line)
        if k=='repeat':
            i,r=models['qwen'].choose(*q)
            result=dict(label=['propose','next_cover','find_cover','clarify'][i],**r)
        else:
            result=models[k].explain(q)
        print(json.dumps(result),flush=True)
