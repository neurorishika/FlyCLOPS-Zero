"""FlyCLOPS-Zero experiments.

Layout: ``experiments/<family>/<experiment>/`` with ``experiment.py`` (exactly one
:class:`flyclopszero.experiments.base.Experiment` subclass) and ``config.yaml``
(numbers only: durations, sizes, colours). Family folders hold the code their
experiments share (``task.py``, ``base.py`` ...) and are imported as regular packages,
e.g. ``from experiments.trail.task import TrailTask``. A folder is an experiment iff it
contains ``experiment.py``. See README.md.
"""
