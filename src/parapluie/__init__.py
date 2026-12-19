""" 
qsalto
======

Provides transformations between several (normalized) quantum weight enumerators, including
- Shor-Laflamme enumerators a, b,
- Rains unitary enumerators a', b',
- and Rains shadow enumerators a''.

"""

from .noise_model import GateInfo, NoiseModel
from .circuit import *