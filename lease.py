"""Process lock so two controllers cannot overwrite one another's commands."""
import os
from bridge import ROOT


class RuntimeLease:
    def __enter__(self):
        runtime=ROOT/'runtime'
        runtime.mkdir(exist_ok=True)
        self.file=(runtime/'controller.lock').open('a+b')
        if self.file.tell()==0:
            self.file.write(b'0')
            self.file.flush()
        self.file.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(self.file.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.file.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            self.file.close()
            raise RuntimeError('Another training, evaluation, or play controller is already running')
        return self

    def __exit__(self,*_):
        self.file.close()  # OS releases the lock even if a process crashes.
