import AppKit
import Carbon
import Darwin
import Foundation

struct ResultadoValidacionISO: Sendable {
    var info: ISOInfo?
    var error: String?
}

enum ConsultaEstado: Sendable {
    case estado(EstadoMotor)
    case sinPython
    case fallo(String)
}

struct TrabajoInstalacion: Sendable {
    var directorio: URL
    var plan: URL
}

struct ResultadoInstalacion: Sendable {
    var canceladoPorAutorizacion: Bool
    var error: String
    var fin: EventoMotor?
}

private struct PlanInstalacion: Encodable {
    var trabajo: String
    var iso: String
    var serie: String
    var usuario_windows: String
    var usuario_mac: String
    var uid: UInt32
    var gid: UInt32
    /// Para que el motor no espere la contraseña si la app se cerró de golpe.
    var app: Int32
}

enum Motor {
    static var rutaMotor: URL {
        #if DEBUG
        // Las pruebas no corren dentro de la app.
        if let otra = ProcessInfo.processInfo.environment["DBM_MOTOR"] { return URL(fileURLWithPath: otra) }
        #endif
        return enLaApp
    }

    private static var enLaApp: URL {
        Bundle.main.resourceURL?.appendingPathComponent("motor/motor.py")
            ?? URL(fileURLWithPath: "/motor/motor.py")
    }

    /// Una app recién descargada que no se movió de sitio corre desde una copia temporal que desaparece al cerrarla.
    static var enSitioProvisional: Bool {
        Bundle.main.bundlePath.contains("/AppTranslocation/")
    }

    static func consultarEstado(simulacion: Bool) -> ConsultaEstado {
        guard FileManager.default.fileExists(atPath: rutaMotor.path) else {
            return .fallo("A la app le falta su motor. Descárgala otra vez.")
        }
        // Sin las herramientas de Apple, /usr/bin/python3 solo abre un aviso del sistema.
        guard correr("/usr/bin/xcode-select", ["-p"]) != nil else { return .sinPython }
        var arguments = ["-I", rutaMotor.path, "estado"]
        if simulacion { arguments.append("--simular") }
        guard let output = ejecutarPython(arguments) else { return .fallo("No se pudo revisar este Mac.") }
        do {
            return .estado(try JSONDecoder().decode(EstadoMotor.self, from: output))
        } catch {
            return .fallo("El motor devolvió una respuesta no válida.")
        }
    }

    static func pedirHerramientasDeApple() -> Bool {
        correr("/usr/bin/xcode-select", ["--install"]) != nil
    }

    static func validarISO(_ url: URL, simulacion: Bool) -> ResultadoValidacionISO {
        var arguments = ["-I", rutaMotor.path, "iso", "--archivo", url.path]
        if simulacion { arguments.append("--simular") }
        guard let output = ejecutarPython(arguments) else {
            return ResultadoValidacionISO(info: nil, error: "No se pudo ejecutar la comprobación de la ISO.")
        }
        do {
            let info = try JSONDecoder().decode(ISOInfo.self, from: output)
            return ResultadoValidacionISO(info: info, error: nil)
        } catch {
            return ResultadoValidacionISO(info: nil, error: "El motor devolvió una respuesta no válida: \(error.localizedDescription)")
        }
    }

    /// Crea la carpeta de trabajo con su plan. La ISO se clona dentro: en APFS no ocupa nada, y así el motor, que corre como
    /// root, no necesita permiso para leer Descargas ni un disco extraíble.
    static func prepararTrabajo(iso: URL, serie: String, usuarioWindows: String, usuarioMac: String) throws -> TrabajoInstalacion {
        let support = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        let root = support.appendingPathComponent("DualBootM4", isDirectory: true)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        try FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: root.path)

        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.timeZone = TimeZone.current
        formatter.dateFormat = "yyyyMMdd-HHmmss"
        let name = "trabajo-\(formatter.string(from: Date()))-\(UUID().uuidString.prefix(8).lowercased())"
        let directory = root.appendingPathComponent(name, isDirectory: true)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: false, attributes: [.posixPermissions: 0o700])

        let fifo = directory.appendingPathComponent("clave.fifo")
        guard mkfifo(fifo.path, mode_t(0o600)) == 0 else {
            throw POSIXError(POSIXErrorCode(rawValue: errno) ?? .EIO)
        }

        let copia = directory.appendingPathComponent("windows.iso")
        do {
            try FileManager.default.copyItem(at: iso, to: copia)
        } catch {
            try? FileManager.default.removeItem(at: directory)
            throw error
        }

        let plan = directory.appendingPathComponent("plan.json")
        let value = PlanInstalacion(
            trabajo: directory.path,
            iso: copia.path,
            serie: serie,
            usuario_windows: usuarioWindows,
            usuario_mac: usuarioMac,
            uid: getuid(),
            gid: getgid(),
            app: getpid()
        )
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys]
        try escribirProtegido(encoder.encode(value), en: plan)
        return TrabajoInstalacion(directorio: directory, plan: plan)
    }

    static func instalar(
        trabajo: TrabajoInstalacion,
        ensayo: Bool,
        simulacion: Bool,
        alEvento: @escaping @Sendable (EventoMotor) -> Void
    ) async -> ResultadoInstalacion {
        await withCheckedContinuation { continuacion in
            DispatchQueue.global(qos: .userInitiated).async {
                continuacion.resume(returning: conducir(trabajo: trabajo, ensayo: ensayo, simulacion: simulacion, alEvento: alEvento))
            }
        }
    }

    private static func conducir(
        trabajo: TrabajoInstalacion,
        ensayo: Bool,
        simulacion: Bool,
        alEvento: (EventoMotor) -> Void
    ) -> ResultadoInstalacion {
        var orden = ["/usr/bin/python3", "-I", rutaMotor.path, "instalar", "--plan", trabajo.plan.path]
        if ensayo { orden.append("--ensayo") }
        let proceso = Process(), tuberia = Pipe()
        if simulacion {
            proceso.executableURL = URL(fileURLWithPath: orden[0])
            proceso.arguments = Array(orden.dropFirst()) + ["--simular"]
        } else {
            let motivo = ensayo
                ? "DualBootM4 va a comprobar tus discos. No cambia nada en ellos."
                : "DualBootM4 va a borrar el disco externo que elegiste, instalar Windows y añadir su arranque a este Mac."
            let guion = "do shell script \(citaAppleScript(orden.map(citaShell).joined(separator: " "))) "
                + "with prompt \(citaAppleScript(motivo)) with administrator privileges"
            proceso.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
            proceso.arguments = ["-e", guion]
        }
        proceso.standardOutput = tuberia
        proceso.standardError = tuberia

        let lector = LectorEventos(archivo: trabajo.directorio.appendingPathComponent("eventos.jsonl"))
        do {
            try proceso.run()
        } catch {
            return ResultadoInstalacion(canceladoPorAutorizacion: false, error: error.localizedDescription, fin: nil)
        }
        while proceso.isRunning {
            lector.leer(alEvento)
            Thread.sleep(forTimeInterval: 0.15)
        }
        lector.leer(alEvento) // lo último se escribe justo antes de salir

        let salida = String(data: tuberia.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
        return ResultadoInstalacion(
            canceladoPorAutorizacion: lector.fin == nil && salida.contains("(-128)"),
            error: String(salida.trimmingCharacters(in: .whitespacesAndNewlines).suffix(400)),
            fin: lector.fin
        )
    }

    static func enviarClave(_ clave: String, en directorio: URL) {
        // Sin esperar: si el motor ya no está al otro lado, abrir falla en vez de quedarse colgado.
        let descriptor = open(directorio.appendingPathComponent("clave.fifo").path, O_WRONLY | O_NONBLOCK)
        guard descriptor >= 0 else { return }
        var bytes = Data(clave.utf8)
        bytes.append(0x0A)
        bytes.withUnsafeBytes { zona in
            guard let base = zona.baseAddress else { return }
            _ = write(descriptor, base, zona.count)
        }
        bytes.resetBytes(in: 0..<bytes.count)
        _ = close(descriptor)
    }

    static func apagarMac() -> Bool {
        let target = NSAppleEventDescriptor(bundleIdentifier: "com.apple.loginwindow")
        let event = NSAppleEventDescriptor(
            eventClass: AEEventClass(kCoreEventClass),
            eventID: AEEventID(kAEShutDown),
            targetDescriptor: target,
            returnID: AEReturnID(kAutoGenerateReturnID),
            transactionID: AETransactionID(kAnyTransactionID)
        )
        do {
            _ = try event.sendEvent(options: .dontRecord, timeout: 30)
            return true
        } catch {
            return false
        }
    }

    static func citaShell(_ value: String) -> String {
        "'" + value.replacingOccurrences(of: "'", with: "'\\''") + "'"
    }

    private static func citaAppleScript(_ value: String) -> String {
        "\"" + value
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
            .replacingOccurrences(of: "\n", with: "\\n") + "\""
    }

    private static func ejecutarPython(_ arguments: [String]) -> Data? {
        correr("/usr/bin/python3", arguments)
    }

    private static func correr(_ programa: String, _ arguments: [String]) -> Data? {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: programa)
        process.arguments = arguments
        let pipe = Pipe()
        process.standardOutput = pipe
        process.standardError = FileHandle.nullDevice
        do {
            try process.run()
            pipe.fileHandleForWriting.closeFile()
            let data = pipe.fileHandleForReading.readDataToEndOfFile()
            process.waitUntilExit()
            return process.terminationStatus == 0 ? data : nil
        } catch {
            return nil
        }
    }

    private static func escribirProtegido(_ data: Data, en url: URL) throws {
        let descriptor = open(url.path, O_WRONLY | O_CREAT | O_EXCL, mode_t(0o600))
        guard descriptor >= 0 else {
            throw POSIXError(POSIXErrorCode(rawValue: errno) ?? .EIO)
        }
        defer { _ = close(descriptor) }
        try data.withUnsafeBytes { rawBuffer in
            guard let base = rawBuffer.baseAddress else { return }
            var written = 0
            while written < rawBuffer.count {
                let amount = write(descriptor, base.advanced(by: written), rawBuffer.count - written)
                if amount < 0 {
                    throw POSIXError(POSIXErrorCode(rawValue: errno) ?? .EIO)
                }
                written += amount
            }
        }
    }
}

/// Sigue `eventos.jsonl` mientras el motor lo escribe. Empieza al final: un reintento añade al mismo archivo.
private final class LectorEventos {
    private let archivo: URL
    private var leido: UInt64
    private var resto = Data()
    private(set) var fin: EventoMotor?

    init(archivo: URL) {
        self.archivo = archivo
        let atributos = try? FileManager.default.attributesOfItem(atPath: archivo.path)
        leido = (atributos?[.size] as? NSNumber)?.uint64Value ?? 0
    }

    func leer(_ alEvento: (EventoMotor) -> Void) {
        guard let f = try? FileHandle(forReadingFrom: archivo) else { return }
        defer { try? f.close() }
        guard (try? f.seek(toOffset: leido)) != nil, let nuevo = try? f.readToEnd(), !nuevo.isEmpty else { return }
        leido += UInt64(nuevo.count)
        resto.append(nuevo)
        while let salto = resto.firstIndex(of: 0x0A) {
            let linea = Data(resto[resto.startIndex..<salto])
            resto = Data(resto[resto.index(after: salto)...])
            guard let evento = try? JSONDecoder().decode(EventoMotor.self, from: linea) else { continue }
            if evento.t == "fin" { fin = evento }
            alEvento(evento)
        }
    }
}
