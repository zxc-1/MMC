"""Composition root for MMC. Physical drivers are supplied only here."""
from measurement.operations import Runtime
from measurement.station import Station
from drivers.station_bench import Bench
import middleware as drivers


def runtime(root, factory=Bench):
    return Runtime(Station(factory, root=root))
