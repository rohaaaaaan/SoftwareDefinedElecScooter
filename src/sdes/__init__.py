"""
SDES — Software-Defined Electric Scooter 
=========================================
A complete SDV architecture demo built on Ubuntu + Python + ZeroMQ.

Architecture:
    Each vehicle subsystem runs as an independent systemd service.
    Services communicate via ZeroMQ PUB/SUB message bus.
    The VCU orchestrates all subsystems and enforces safety.

Subsystems:
    SYS-01: Battery Management System (BMS)
    SYS-02: Motor Controller (ESC/VESC interface)
    SYS-03: Steering & Rider Inputs
    SYS-04: Brake System (Regen + Mechanical)
    SYS-05: Tyre/Wheel Monitoring
    SYS-06: Instrument Panel Cluster (IPC)
    SYS-07: Suspension Monitoring
    SYS-08: Vehicle Control Unit (VCU)
    SYS-09: Connectivity Module

Author: Rohan
License: MIT
"""

__version__ = "0.1.0"
__author__ = "Rohan"
