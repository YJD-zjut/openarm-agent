"""Isolated fixed controls. Reuse E's full protocol."""
import sys
from rua_e import control
from rua_f.sensor import Observer


class Measured(Observer,control.Body):
    pass


def run(case,cls):
    original=control.Body
    try:
        control.Body=cls
        control.fixed(case,'place')
    finally:
        control.Body=original


if __name__=='__main__':
    run(sys.argv[1],Measured)
