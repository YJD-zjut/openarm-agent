"""One-way, lossless observer for the isolated 3.6.0 implicitfast simulations.

The controller and all stops run synchronously as before. Only the solve
recording is piped out. The sink gets immutable copies of post-step arrays,
never a model, shared state, callable, command channel or inherited writer fd.
For the design comparison with ORA ExecutionCapture see the registered trial.
"""
import json,struct,subprocess,sys
from hashlib import sha256
from pathlib import Path
from time import monotonic_ns
import numpy as np


# Discrete header and numeric columns. No deserialization of Python objects.
HEADER=struct.Struct('<QII')
AXES=struct.Struct('<7d')  # solve/next, tcp xyz, both actual slides
OBJECT=struct.Struct('<5d')  # body xyz and pre- and post-step vertical speed
END=struct.Struct('<Q32s')


def reference(m,run,layout,roles):
    targets=[]
    for i,name in enumerate(layout):
        b=m.body('object'+str(i))
        targets.append((name,int(b.id),int(b.dofadr[0])+2,float(b.mass[0])))
    return dict(run=run.name,targets=targets,geom_body=m.geom_bodyid.tolist(),roles=roles,
                dt=float(m.opt.timestep),g=float(m.opt.gravity[2]))


class SolvePipe:
    def __init__(self,m,run,layout,roles):
        from plan import TCP
        info=reference(m,run,layout,roles)
        self.dir=run
        self.tcp=m.body(TCP).id
        self.targets=info['targets']
        self.count=0
        self.wait_ns=self.peak_ns=0
        self.hash=sha256()
        self.closed=False
        self.start_ns=monotonic_ns()
        # One bounded data pipe. The separate startup byte cannot carry
        # actions; it just ensures the writer starts before the first solve.
        self.child=subprocess.Popen([sys.executable,'-IBu',str(Path(__file__).resolve())],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,close_fds=True,
            bufsize=65536,cwd=run,env=dict(LANG='C.UTF-8',OPENBLAS_NUM_THREADS='1',
                                          OMP_NUM_THREADS='1',PYTHONNOUSERSITE='1'))
        self.pipe=self.child.stdin
        try:
            self.write(json.dumps(info,separators=(',',':'),allow_nan=False).encode()+b'\n')
            self.pipe.flush()
            if self.child.stdout.read(1)!=b'1':
                raise RuntimeError('missing solve writer')
        except BaseException:
            try:self.pipe.close()
            finally:self.child.wait()
            raise
        finally:self.child.stdout.close()
        self.boot_ns=monotonic_ns()-self.start_ns

    def write(self,data):
        t=monotonic_ns()
        if self.pipe.write(data)!=len(data):raise OSError('incomplete solve capture')
        elapsed=monotonic_ns()-t
        self.wait_ns+=elapsed
        self.peak_ns=max(self.peak_ns,elapsed)
        self.hash.update(data)

    def capture(self,mj,m,d,t,before,stage):
        name=stage.encode()
        n=d.ncon
        if self.closed or not name:raise RuntimeError('invalid solve phase')
        c=d.contact
        # mj_step(implicitfast) retains pre-step poses and solved constraints.
        # Read every native contact force here while the solve is current.
        forces=np.zeros((n,6))
        addr,excluded=c.efc_address,c.exclude
        for j in range(n):
            if addr[j]>=0 and not excluded[j]:
                mj.mj_contactForce(m,d,j,forces[j])
        parts=[HEADER.pack(self.count,n,len(name)),name,
               AXES.pack(t,d.time,*d.xpos[self.tcp],*d.qpos[16:18])]
        for _,k,v,_ in self.targets:
            parts.append(OBJECT.pack(*d.xpos[k],before[v],d.qvel[v]))
        for a in (c.geom,addr,excluded,c.dist,c.pos,c.frame,forces):
            parts.append(a.tobytes())
        self.write(b''.join(parts))
        self.count+=1

    def close(self):
        if self.closed:return
        start=monotonic_ns()
        self.closed=True
        try:
            end=END.pack(self.count,self.hash.digest())
            if self.pipe.write(HEADER.pack(self.count,0,0)+end)!=HEADER.size+len(end):
                raise OSError('incomplete solve footer')
        finally:
            try:self.pipe.close()
            finally:rc=self.child.wait()
        if rc:raise RuntimeError('solve writer failed')
        result=json.loads((self.dir/'solve-writer.json').read_bytes())
        if (result['steps']!=self.count or result['rows']!=self.count*len(self.targets)
                or result['bytes_sha256']!=self.hash.hexdigest()):
            raise RuntimeError('solve stream mismatch')
        with (self.dir/'solve-capture.json').open('x') as f:
            json.dump(dict(**result,send_ns=self.wait_ns,peak_send_ns=self.peak_ns,
                           boot_ns=self.boot_ns,drain_ns=monotonic_ns()-start),f,allow_nan=False)


class Forces:
    def __init__(self,forces):
        self.forces=forces

    def mj_contactForce(self,m,d,i,target):
        target[:]=self.forces[i]


def write_stream(source,path,ready=None):
    """Decode only numeric columns, replay the existing record and channels formatters."""
    from types import SimpleNamespace as NS
    import gzip
    from rua_f.loads import record,channels
    count=rows=0
    digest=sha256()
    def consume(n):
        raw=source.read(n)
        if len(raw)!=n:raise EOFError('truncated solve stream')
        digest.update(raw)
        return raw
    header=source.readline()
    cfg=json.loads(header)
    digest.update(header)
    roles={int(k):v for k,v in cfg['roles'].items()}
    m=NS(geom_bodyid=np.asarray(cfg['geom_body'],dtype=np.int32))
    started=monotonic_ns()
    with gzip.open(path/'solve.jsonl.gz','xt',compresslevel=2) as f:
        if ready is not None:
            ready.write(b'1')
            ready.flush()
        while True:
            raw=source.read(HEADER.size)
            if len(raw)!=HEADER.size:raise EOFError('missing solve footer')
            step,n,length=HEADER.unpack(raw)
            if step!=count:raise ValueError('solve sequence')
            if length==0:
                final,h=END.unpack(source.read(END.size))
                if n!=0 or final!=count or h!=digest.digest() or source.read(1):
                    raise ValueError('invalid solve footer or digest')
                break
            digest.update(raw)
            stage=consume(length).decode()
            t,after,*enc=AXES.unpack(consume(AXES.size))
            objects=[OBJECT.unpack(consume(OBJECT.size)) for _ in cfg['targets']]
            def column(size,dtype):
                dt=np.dtype(dtype)
                return np.frombuffer(consume(n*size*dt.itemsize),dt).reshape(n,size)
            geom=column(2,'<i4')
            address=column(1,'<i4').ravel()
            exclude=column(1,'<i4').ravel()
            dist=column(1,'<f8').ravel()
            pos=column(3,'<f8')
            frame=column(9,'<f8')
            forces=Forces(column(6,'<f8'))
            d=NS(ncon=n,contact=[NS(geom=geom[i],efc_address=int(address[i]),exclude=int(exclude[i]),
                         dist=float(dist[i]),pos=pos[i],frame=frame[i]) for i in range(n)])
            for (key,body,_,mass),values in zip(cfg['targets'],objects,strict=True):
                row=record(forces,m,d,{body},roles,key,t)
                a=channels(row,[0,0,1])
                before,now=map(np.float64,values[3:])
                residual=mass*((now-before)/cfg['dt']-cfg['g'])-sum(a[:3])
                row.update(run=cfg['run'],post_s=after,stage=stage,xyz_m=list(values[:3]),
                           tcp_m=enc[:3],slides_m=enc[3:],mass_kg=mass,
                           z_pre_m_s=float(before),z_post_m_s=float(now),net_z_residual_N=float(residual))
                print(json.dumps(row,allow_nan=False,separators=(',',':')),file=f)
                rows+=1
            count+=1
    result=dict(steps=count,rows=rows,bytes_sha256=digest.hexdigest(),writer_ns=monotonic_ns()-started)
    with (path/'solve-writer.json').open('x')as f:json.dump(result,f,allow_nan=False)


if __name__=='__main__':
    # Explicit import root, isolated interpreter, no agent session or worker model.
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    write_stream(sys.stdin.buffer,Path.cwd(),sys.stdout.buffer)
