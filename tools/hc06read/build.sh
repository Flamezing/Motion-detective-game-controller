#!/bin/sh
# Build hc06read (macOS only, needs Xcode Command Line Tools)
cd "$(dirname "$0")" && swiftc -O main.swift -o hc06read -framework IOBluetooth \
  -Xlinker -sectcreate -Xlinker __TEXT -Xlinker __info_plist -Xlinker Info.plist
