import sys
from . import physical
args=sys.argv[1:]
if args[:1]==['physical']:
    args=args[1:]
if args[:1]==['warning']:
    args[0]='replay'
if args[:1]==['reproduce']:
    from . import reproduction as reproduce
    if args[1:]==['--list']:
        for name,(_,_,description) in reproduce.KITS.items():
            print(name,description)
    else:
        import argparse
        parser=argparse.ArgumentParser(prog="python -m spacewx reproduce")
        parser.add_argument("study",choices=["all",*reproduce.KITS])
        parser.add_argument("--out",required=True)
        parser.add_argument("--full",action="store_true")
        opts=parser.parse_args(args[1:])
        print(physical.reproduce(opts.study,opts.out,opts.full))
else:
    physical.main(args)
