// hc06read - read an HC-06 directly over RFCOMM, bypassing /dev/cu.HC-06.
// macOS 26 bluetoothd attaches its built-in "Braille" profile to any SPP
// device and steals RFCOMM channel 1, so the tty gets no data. This tool
// drops that connection and opens the channel itself.
//
// usage: hc06read [address] [seconds]   (seconds 0 = run until Ctrl-C)
import Foundation
import IOBluetooth

let args = CommandLine.arguments
let address = args.count > 1 ? args[1] : "98-DA-60-0F-F1-13"
let seconds = args.count > 2 ? Double(args[2]) ?? 0 : 0
let channelID: BluetoothRFCOMMChannelID = 1

func log(_ s: String) {
    FileHandle.standardError.write(("[hc06read] " + s + "\n").data(using: .utf8)!)
}

final class Reader: NSObject, IOBluetoothRFCOMMChannelDelegate {
    let device: IOBluetoothDevice
    var channel: IOBluetoothRFCOMMChannel?
    var clearedOnce = false

    init(device: IOBluetoothDevice) { self.device = device }

    func connect() -> Bool {
        for attempt in 1...5 {
            if device.isConnected() {
                log("device busy (likely the system Braille profile), dropping connection…")
                device.closeConnection()
                Thread.sleep(forTimeInterval: 1.5)
            }
            log("connecting to \(address) (attempt \(attempt)/5)…")
            var ch: IOBluetoothRFCOMMChannel? = nil
            let r = device.openRFCOMMChannelSync(&ch, withChannelID: channelID, delegate: self)
            if r == kIOReturnSuccess, let ch = ch {
                channel = ch
                // First connect: clear the terminal so data starts on a clean
                // screen. Skipped on reconnects and when output is redirected.
                if !clearedOnce && isatty(STDOUT_FILENO) != 0 {
                    FileHandle.standardOutput.write("\u{1B}[H\u{1B}[2J\u{1B}[3J".data(using: .utf8)!)
                }
                clearedOnce = true
                log("connected (attempt \(attempt)), mtu \(ch.getMTU())")
                return true
            }
            log(String(format: "open failed (attempt %d): 0x%08x", attempt, r))
            Thread.sleep(forTimeInterval: 1.0)
        }
        return false
    }

    func rfcommChannelData(_ rfcommChannel: IOBluetoothRFCOMMChannel!,
                           data dataPointer: UnsafeMutableRawPointer!, length dataLength: Int) {
        FileHandle.standardOutput.write(Data(bytes: dataPointer, count: dataLength))
    }

    func rfcommChannelClosed(_ rfcommChannel: IOBluetoothRFCOMMChannel!) {
        log("channel closed, reconnecting…")
        channel = nil
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) {
            if !self.connect() { log("giving up"); exit(1) }
        }
    }

    func close() {
        channel?.close()
        device.closeConnection()
    }
}

guard let device = IOBluetoothDevice(addressString: address) else {
    log("bad address \(address)"); exit(2)
}
let reader = Reader(device: device)

// Ctrl-C (SIGINT) or a parent program stopping us (SIGTERM, e.g. the Python
// game): release the RFCOMM channel and the connection before exiting.
var signalSources: [DispatchSourceSignal] = []
for sig in [SIGINT, SIGTERM] {
    signal(sig, SIG_IGN)
    let src = DispatchSource.makeSignalSource(signal: sig, queue: .main)
    src.setEventHandler { reader.close(); log("bye"); exit(0) }
    src.resume()
    signalSources.append(src)
}

guard reader.connect() else { log("could not open RFCOMM channel"); exit(1) }

if seconds > 0 {
    RunLoop.main.run(until: Date(timeIntervalSinceNow: seconds))
    reader.close()
} else {
    RunLoop.main.run()
}
