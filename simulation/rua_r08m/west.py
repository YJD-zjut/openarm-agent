"""Measured reference option on the independent, physically witnessed layout."""
from .episode import main
from .paired_world import West
from .reference import Referenced


class Historical(West, Referenced):
    pass


if __name__ == '__main__':
    main(Historical)
