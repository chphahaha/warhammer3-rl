"""Explicit enable/disable and stop controls for this research bridge."""
import argparse
from bridge import ROOT


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('operation',choices=['off','observe','train','play','stop','clear-stop'])
    args=p.parse_args()
    runtime=ROOT/'runtime'
    runtime.mkdir(exist_ok=True)
    if args.operation=='stop':
        (runtime/'stop.txt').write_text('stop\n',encoding='ascii')
        print('The Python controller stops after its current acknowledged step.')
    elif args.operation=='clear-stop':
        (runtime/'stop.txt').unlink(missing_ok=True)
    else:
        (runtime/'enabled.txt').write_text(args.operation+'\n',encoding='ascii')
        print('Mode applies when the next battle loads: '+args.operation)
