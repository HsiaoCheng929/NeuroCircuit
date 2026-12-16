#!/usr/bin/env python3
"""BrainLink Lite / ThinkGear binary COM bridge for NeuroCircuit.

Reads 0xAA 0xAA ThinkGear frames, verifies packet checksums, extracts CODE
0x80 signed 16-bit raw EEG, and sends 128-sample batches to the local game
server's /api/ingest/eeg endpoint.  The headset must already output RAW data
at ~512 Hz; this script does NOT configure the headset or send commands.

Connect the paired BrainLink Lite outgoing serial port before calibration.

Usage:
    py -m pip install pyserial
    py brainlink_lite_bridge.py --list-ports
    py brainlink_lite_bridge.py --port COM4 --monitor-only
    py brainlink_lite_bridge.py --port COM4
"""
import argparse
import json
import time
from collections import deque
from urllib.request import Request, urlopen


class ThinkGearParser:
    """Chunk-agnostic, checksum-validated ThinkGear packet decoder."""
    SYNC = b'\xaa\xaa'
    MAX_PAYLOAD = 169

    def __init__(self):
        self.buffer = bytearray()
        self.good_packets = 0
        self.bad_checksum = 0
        self.malformed_rows = 0

    def feed(self, chunk):
        """Return [('quality', 0..255), ('raw', signed_int), ...] in order."""
        self.buffer.extend(chunk)
        events = []
        while True:
            start = self.buffer.find(self.SYNC)
            if start < 0:
                # Preserve a final solitary sync byte for the next chunk.
                tail = b'\xaa' if self.buffer.endswith(b'\xaa') else b''
                self.buffer[:] = tail
                break
            if start:
                del self.buffer[:start]
            if len(self.buffer) < 3:
                break
            size = self.buffer[2]
            if size == 0xAA:
                # Consecutive sync bytes: the last pair may be the header.
                del self.buffer[0]
                continue
            if size > self.MAX_PAYLOAD:
                del self.buffer[0]
                continue
            packet_length = size + 4
            if len(self.buffer) < packet_length:
                break
            payload = self.buffer[3:3 + size]
            checksum = (~sum(payload)) & 0xFF
            if checksum != self.buffer[3 + size]:
                self.bad_checksum += 1
                del self.buffer[0]
                continue
            self.good_packets += 1
            del self.buffer[:packet_length]
            events.extend(self.parse_payload(payload))
        return events

    def parse_payload(self, payload):
        i = 0
        results = []
        n = len(payload)
        while i < n:
            exlevel = 0
            while i < n and payload[i] == 0x55:
                exlevel += 1
                i += 1
            if i >= n:
                self.malformed_rows += 1
                break
            code = payload[i]
            i += 1
            if code >= 0x80:
                if i >= n:
                    self.malformed_rows += 1
                    break
                size = payload[i]
                i += 1
            else:
                size = 1
            if i + size > n:
                self.malformed_rows += 1
                break
            value = payload[i:i + size]
            i += size
            if exlevel == 0 and code == 0x02 and size == 1:
                results.append(('quality', int(value[0])))
            elif exlevel == 0 and code == 0x80 and size == 2:
                raw = int.from_bytes(value, 'big', signed=True)
                results.append(('raw', raw))
        return results


def post_samples(server, samples):
    url = server.rstrip('/') + '/api/ingest/eeg'
    payload = json.dumps({'samples': samples}).encode('utf-8')
    req = Request(url, data=payload, headers={'Content-Type': 'application/json'})
    with urlopen(req, timeout=3) as resp:
        resp.read()


def main(argv=None):
    ap = argparse.ArgumentParser(description='BrainLink Lite binary EEG -> NeuroCircuit')
    ap.add_argument('--port', help='Windows Bluetooth OUTGOING COM port (e.g., COM4)')
    ap.add_argument('--baud', type=int, default=57600,
                    help='Serial baud rate; default 57600 for BrainLink Lite')
    ap.add_argument('--server', default='http://127.0.0.1:8765')
    ap.add_argument('--list-ports', action='store_true')
    ap.add_argument('--monitor-only', action='store_true',
                    help='Print signal quality/rate; do not send to the game')
    ap.add_argument('--seconds', type=float, default=0,
                    help='Stop after N seconds (0 = keep running)')
    ap.add_argument('--quality-max', type=int, default=100,
                    help='Pause forwarding when latest ThinkGear poor signal exceeds this; 200 = no contact')
    args = ap.parse_args(argv)
    if not 0 <= args.quality_max <= 255:
        ap.error('--quality-max must be 0..255')
    try:
        import serial
        from serial.tools import list_ports
    except ImportError:
        ap.error('pyserial missing: run  py -m pip install pyserial')
    if args.list_ports:
        for port in list_ports.comports():
            print(f'{port.device:8} {port.description}')
        return 0
    if not args.port:
        ap.error('--port is required unless --list-ports is used')

    parser = ThinkGearParser()
    pending = []
    accepted = rejected = streamed = 0
    latest_quality = None
    connection_t0 = report_t0 = time.monotonic()
    print(f'Opening {args.port} at {args.baud} baud; monitor-only={args.monitor_only}', flush=True)
    print('IMPORTANT: Close the lab 115-1_brainlink.exe first; only one process can own the COM port.', flush=True)
    try:
        with serial.Serial(args.port, args.baud, timeout=0.25) as stream:
            while not args.seconds or time.monotonic() - connection_t0 < args.seconds:
                chunk = stream.read(max(1, stream.in_waiting or 64))
                for kind, value in parser.feed(chunk):
                    if kind == 'quality':
                        latest_quality = value
                    elif kind == 'raw':
                        accepted += 1
                        if latest_quality is not None and latest_quality > args.quality_max:
                            rejected += 1
                            pending.clear()
                            continue
                        pending.append(value)
                        if len(pending) >= 128:
                            if not args.monitor_only:
                                try:
                                    post_samples(args.server, pending)
                                except Exception as exc:
                                    print(f'Cannot POST EEG to game: {exc}', flush=True)
                                    pending.clear()
                                    continue
                            streamed += len(pending)
                            pending.clear()
                now = time.monotonic()
                if now - report_t0 >= 5:
                    elapsed = now - report_t0
                    rate = accepted / elapsed
                    print(f'RAW rate={rate:.1f}/s, signal quality={latest_quality}, '
                          f'forwarded={streamed}, blocked={rejected}, '
                          f'valid packets={parser.good_packets}, checksum errors={parser.bad_checksum}', flush=True)
                    if rate < 400:
                        print('RAW rate too low. Check headset contact, correct COM port, baud 57600, '
                              'and whether device is outputting RAW samples.', flush=True)
                    if latest_quality is not None and latest_quality >= 200:
                        print('Headset reports no skin contact. Adjust headband before playing.', flush=True)
                    accepted = rejected = streamed = 0
                    report_t0 = now
    except KeyboardInterrupt:
        print('\nStopped.')
    except Exception as exc:
        print(f'Could not read BrainLink port: {exc}', flush=True)
        print('Check: paired Bluetooth, outgoing COM port, close the lab recorder, try --list-ports', flush=True)
        return 1
    if parser.good_packets == 0:
        print('No valid ThinkGear packets detected. Port/baud/protocol may differ.', flush=True)
        return 2
    print(f'Done: {parser.good_packets} valid packets, {parser.bad_checksum} bad checksums', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
