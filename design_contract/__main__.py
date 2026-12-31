import argparse
import json
from .fixtures import demo

def main():
    p=argparse.ArgumentParser(description="Selected offline design-regression fixture (not owner authorization)")
    sp=p.add_subparsers(dest="command",required=True)
    d=sp.add_parser("demo",help="emit a redacted synthetic report")
    d.add_argument("--scenario",choices=("pass","fail","unknown","unknown_missing_viewport"),default="fail")
    args=p.parse_args()
    if args.command=="demo":
        print(json.dumps(demo(args.scenario),sort_keys=True,indent=2))

if __name__=="__main__":main()
