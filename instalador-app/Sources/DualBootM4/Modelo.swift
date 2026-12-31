import AppKit
import Combine
import Foundation

enum Pantalla: String, CaseIterable, Sendable {
    case elegir
    case elegirSinISO = "elegir-sin-iso"
    case disco
    case revisar
    case confirmar
    case instalando
    case clave
    case terminar
    case ensayado
    case error
}

/// Lo que se sabe del motor antes de poder elegir nada.
enum Carga: Equatable, Sendable {
    case cargando
    case lista
    case sinPython
    case fallo(String)
}

struct MacInfo: Decodable, Sendable {
    var modelo: String
    var nombre: String
    var chip: String
    var compatible: Bool
    var motivo: String?
}

struct HerramientasInfo: Decodable, Sendable {
    var brew: Bool
    var faltan: [String]
}

struct UsuarioInfo: Decodable, Sendable {
    var nombre: String
    var admin: Bool
}

struct EspacioInfo: Decodable, Sendable {
    var libre_gb: Double
    var necesario_gb: Double
}

struct ArranqueInfo: Decodable, Sendable {
    var instalado: Bool
    var predeterminado: Bool
}

struct DiscoInfo: Decodable, Identifiable, Sendable {
    var serie: String
    var modelo: String
    var bytes: Int64
    var conexion: String
    var apto: Bool
    var motivo: String?
    var contenido: String

    var id: String { serie }

    /// Como lo dicen la caja del disco y el Finder: en decimal.
    var tamaño: String {
        ByteCountFormatStyle(style: .file, locale: Locale(identifier: "es")).format(bytes)
    }
}

struct EstadoMotor: Decodable, Sendable {
    var version: Int
    var mac: MacInfo
    var macos: String
    var herramientas: HerramientasInfo
    var usuario: UsuarioInfo
    var espacio: EspacioInfo
    var arranque: ArranqueInfo
    var discos: [DiscoInfo]
    var aviso: String?

    static let vacio = EstadoMotor(
        version: 1,
        mac: MacInfo(modelo: "", nombre: "Mac", chip: "", compatible: true, motivo: nil),
        macos: "",
        herramientas: HerramientasInfo(brew: true, faltan: []),
        usuario: UsuarioInfo(nombre: NSUserName(), admin: true),
        espacio: EspacioInfo(libre_gb: 0, necesario_gb: 0),
        arranque: ArranqueInfo(instalado: false, predeterminado: false),
        discos: []
    )

    /// Solo para las capturas de la documentación.
    static let demostracion = EstadoMotor(
        version: 1,
        mac: MacInfo(modelo: "Mac16,10", nombre: "Mac mini", chip: "Apple M4", compatible: true, motivo: nil),
        macos: "27.2",
        herramientas: HerramientasInfo(brew: true, faltan: []),
        usuario: UsuarioInfo(nombre: "ana", admin: true),
        espacio: EspacioInfo(libre_gb: 120, necesario_gb: 45),
        arranque: ArranqueInfo(instalado: false, predeterminado: false),
        discos: [
            DiscoInfo(serie: "DEMO-NVME-01", modelo: "SSD NVMe de ejemplo", bytes: 2_000_398_934_016, conexion: "Thunderbolt", apto: true, motivo: nil, contenido: "Vacío"),
            DiscoInfo(serie: "DEMO-USB-02", modelo: "Unidad USB", bytes: 128_000_000_000, conexion: "USB 3", apto: false, motivo: "Va por USB y así no enseña su número de serie: hace falta una caja Thunderbolt o USB4 con un SSD NVMe.", contenido: "Fotos")
        ]
    )
}

struct ISOInfo: Decodable, Sendable {
    var apta: Bool
    var build: String?
    var idioma: String?
    var edicion: String?
    var motivo: String?
}

struct FaseUI: Identifiable, Sendable {
    var id: String
    var titulo: String
}

struct EventoMotor: Decodable, Sendable {
    var t: String
    var id: String?
    var estado: String?
    var fraccion: Double?
    var texto: String?
    var que: String?
    var error: String?
    var linea: String?
    var ok: Bool?
    var perfil: String?
    var registro: String?
    var titulo: String?
    var detalle: String?
    var cambios: String?
    var reintentar: Bool?
    var ensayo: Bool?
}

@MainActor
final class Modelo: ObservableObject {
    /// La app pregunta aquí antes de dejarse cerrar.
    static weak var actual: Modelo?

    @Published var pantalla: Pantalla = .elegir
    @Published var estado = EstadoMotor.vacio
    @Published var carga: Carga = .cargando
    @Published var rutaISO: URL?
    @Published var iso: ISOInfo?
    @Published var errorISO: String?
    @Published var serieSeleccionada = ""
    @Published var usuarioWindows = ""
    @Published var progreso: Double?
    @Published var textoProgreso = "Preparando la instalación"
    @Published var fases: [String: String] = [:]
    @Published var registro: [String] = []
    @Published var errorTitulo = "No se pudo completar la instalación"
    @Published var errorDetalle = ""
    @Published var errorCambios = "ninguno"
    @Published var puedeReintentar = false
    @Published var rutaPerfil: URL?
    @Published var mostrarConfirmacion = false
    @Published var mostrarDetalles = false
    @Published var mostrarClave = false
    @Published var claveMac = ""
    @Published var errorClave: String?
    @Published var puntoSinRetorno = false
    @Published var cancelando = false
    @Published var trabajando = false
    @Published var ensayo = false
    @Published var mensajeAccion: String?
    @Published private(set) var consultando = false
    @Published private(set) var comprobandoClave = false
    /// Sin «Acceso total al disco» macOS no deja leer ni escribir los discos, ni siquiera como administrador.
    @Published private(set) var accesoTotal = true
    /// Si este Mac ya tenía el arranque antes de instalar: entonces puede que ya esté enrolado.
    @Published private(set) var teniaArranque = false

    let simulacion: Bool
    let esCaptura: Bool
    private var trabajo: TrabajoInstalacion?
    private var recibioFin = false
    /// Solo en memoria y solo mientras trabaja: abre sudo al empezar y elige el disco de arranque al final.
    private var clave: String?
    /// Lo que espera a que haya contraseña. Si no hay nada esperando, la hoja contesta al motor.
    private var alTenerClave: (() -> Void)?

    init(pantallaCaptura: Pantalla? = nil) {
        simulacion = ProcessInfo.processInfo.environment["DBM_SIMULAR"] == "1"
            || ProcessInfo.processInfo.arguments.contains("--simular")
        esCaptura = pantallaCaptura != nil
        if let pantallaCaptura { prepararCaptura(pantallaCaptura) }
        if !esCaptura { Self.actual = self }
    }

    private func prepararCaptura(_ captura: Pantalla) {
        pantalla = captura
        carga = .lista
        estado = .demostracion
        serieSeleccionada = estado.discos[0].serie
        usuarioWindows = "ana"
        if captura == .elegirSinISO {
            accesoTotal = false
        } else {
            rutaISO = URL(fileURLWithPath: "/Users/Shared/Windows11-arm64.iso")
            iso = ISOInfo(apta: true, build: "26300.9457", idioma: "es-MX", edicion: "Windows 11 Pro")
        }
        fases = ["preparar": "hecha", "descargar": "hecha", "disco": "hecha", "windows": "activa"]
        progreso = 0.42
        textoProgreso = "Copiando Windows al disco"
        puntoSinRetorno = captura == .instalando || captura == .clave
        rutaPerfil = URL(fileURLWithPath: "/Users/Shared/DualBootM4-perfil-portatil.json")
        errorTitulo = "Windows quedó instalado, pero sin todos los drivers"
        errorDetalle = "Se cortó la copia de los drivers."
        errorCambios = "externo"
        puedeReintentar = true
    }

    var discoSeleccionado: DiscoInfo? {
        estado.discos.first(where: { $0.serie == serieSeleccionada })
    }

    var usuarioValido: Bool {
        usuarioWindows.range(of: "^[A-Za-z0-9-]{1,20}$", options: .regularExpression) != nil
    }

    var hayEspacio: Bool {
        estado.espacio.libre_gb >= estado.espacio.necesario_gb
    }

    /// Todo lo que tiene que estar bien en este Mac antes de elegir disco.
    var macListo: Bool {
        carga == .lista && estado.mac.compatible && estado.usuario.admin && accesoTotal && estado.herramientas.faltan.isEmpty
            && !Motor.enSitioProvisional
    }

    var puedeContinuarDisco: Bool {
        guard let disco = discoSeleccionado else { return false }
        return disco.apto && usuarioValido && hayEspacio
    }

    func miraPermiso() {
        if !esCaptura { accesoTotal = Motor.accesoTotal(simulacion: simulacion) }
    }

    func abrirAccesoTotal() {
        guard let url = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles") else { return }
        NSWorkspace.shared.open(url)
    }

    func cargarEstado() async {
        miraPermiso()
        guard !esCaptura, !consultando, !trabajando else { return }
        consultando = true
        defer { consultando = false }
        let simulacion = simulacion
        let resultado = await Task.detached(priority: .userInitiated) {
            Motor.consultarEstado(simulacion: simulacion)
        }.value
        switch resultado {
        case .estado(let nuevo):
            estado = nuevo
            carga = .lista
            if usuarioWindows.isEmpty { usuarioWindows = Self.usuarioSaneado(nuevo.usuario.nombre) }
            // Un disco recién conectado nunca sustituye al que eligió la persona.
            if discoSeleccionado?.apto != true { serieSeleccionada = "" }
            // Sin las herramientas no se pudo mirar por dentro.
            if let rutaISO, iso?.apta != true { validarISO(rutaISO) }
        case .sinPython:
            carga = .sinPython
        case .fallo(let motivo):
            carga = .fallo(motivo)
        }
    }

    func volverAConsultar() {
        mensajeAccion = nil
        Task { await cargarEstado() }
    }

    func elegirISO() {
        let panel = NSOpenPanel()
        panel.title = "Elegir ISO de Windows"
        panel.message = "Elige la ISO de Windows 11 ARM64."
        panel.allowedContentTypes = [.init(filenameExtension: "iso")!]
        panel.allowsOtherFileTypes = false
        panel.canChooseDirectories = false
        panel.canChooseFiles = true
        guard panel.runModal() == .OK, let url = panel.url else { return }
        validarISO(url)
    }

    func aceptarArchivoArrastrado(_ url: URL) {
        guard url.pathExtension.lowercased() == "iso" else {
            rutaISO = url
            iso = nil
            errorISO = "El archivo debe tener extensión .iso."
            return
        }
        validarISO(url)
    }

    private func validarISO(_ url: URL) {
        rutaISO = url
        iso = nil
        errorISO = nil
        let simulacion = simulacion
        Task {
            let resultado = await Task.detached(priority: .userInitiated) {
                Motor.validarISO(url, simulacion: simulacion)
            }.value
            guard rutaISO == url else { return }
            iso = resultado.info
            if resultado.info?.apta != true {
                errorISO = resultado.info?.motivo ?? resultado.error ?? "No se pudo comprobar la ISO."
            }
        }
    }

    func instalarHerramientas() {
        guard estado.herramientas.brew, !estado.herramientas.faltan.isEmpty else { return }
        let formulas = estado.herramientas.faltan.map(Motor.citaShell).joined(separator: " ")
        let guion = FileManager.default.temporaryDirectory
            .appendingPathComponent("DualBootM4-herramientas-\(UUID().uuidString).command")
        do {
            try Data("#!/bin/zsh\n/opt/homebrew/bin/brew install \(formulas)\necho\necho 'Vuelve a DualBootM4 y pulsa Comprobar otra vez.'\n".utf8)
                .write(to: guion, options: .atomic)
            try FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: guion.path)
            NSWorkspace.shared.open(guion)
        } catch {
            mensajeAccion = "No se pudo abrir Terminal: \(error.localizedDescription)"
        }
    }

    func abrirHomebrew() {
        guard let url = URL(string: "https://brew.sh/es/") else { return }
        NSWorkspace.shared.open(url)
    }

    func instalarPython() {
        if !Motor.pedirHerramientasDeApple() {
            mensajeAccion = "No se pudo abrir el instalador. En Terminal: xcode-select --install"
        }
    }

    // MARK: Instalar, ensayar y reintentar

    func comenzar(ensayo: Bool) {
        guard let disco = discoSeleccionado, let rutaISO, iso?.apta == true, puedeContinuarDisco, !trabajando else { return }
        self.ensayo = ensayo
        let usuarioWindows = usuarioWindows, usuarioMac = estado.usuario.nombre
        conClave {
            self.teniaArranque = self.estado.arranque.instalado
            self.trabajo = nil
            self.fases = [:]
            self.registro = []
            self.puntoSinRetorno = false
            self.ejecutar {
                try await Task.detached(priority: .userInitiated) {
                    try Motor.prepararTrabajo(iso: rutaISO, serie: disco.serie, usuarioWindows: usuarioWindows, usuarioMac: usuarioMac)
                }.value
            }
        }
    }

    /// El mismo plan otra vez: el motor sigue desde la fase que falló.
    func reintentar() {
        guard let trabajo, !trabajando else { return }
        conClave {
            self.fases = self.fases.filter { $0.value != "error" }
            // Una cancelación que llegó tarde no debe parar el intento nuevo. El motor no la borra: puede ser de este mismo intento.
            try? FileManager.default.removeItem(at: trabajo.directorio.appendingPathComponent("cancelar"))
            self.ejecutar { trabajo }
        }
    }

    /// El motor corre como administrador: antes de empezar hay que tener la contraseña, ya comprobada.
    private func conClave(_ seguir: @escaping () -> Void) {
        guard Motor.pideClave(simulacion: simulacion) else { return seguir() }
        // Una hoja no se abre mientras otra se está cerrando.
        let espera = mostrarConfirmacion ? 0.6 : 0
        mostrarConfirmacion = false
        errorClave = nil
        alTenerClave = seguir
        DispatchQueue.main.asyncAfter(deadline: .now() + espera) { self.mostrarClave = self.alTenerClave != nil }
    }

    private func ejecutar(_ preparar: @escaping () async throws -> TrabajoInstalacion) {
        pantalla = .instalando
        mostrarConfirmacion = false
        trabajando = true
        cancelando = false
        recibioFin = false
        progreso = nil
        textoProgreso = "Preparando la carpeta de trabajo"
        errorClave = nil
        mensajeAccion = nil
        Task {
            defer { clave = nil }
            do {
                let trabajo = try await preparar()
                self.trabajo = trabajo
                textoProgreso = simulacion ? "Simulando" : "Empezando"
                let resultado = await Motor.instalar(trabajo: trabajo, clave: clave, ensayo: ensayo, simulacion: simulacion) { evento in
                    DispatchQueue.main.async {
                        MainActor.assumeIsolated { self.procesar(evento) }
                    }
                }
                trabajando = false
                mostrarClave = false
                if !recibioFin {
                    if let fin = resultado.fin {
                        procesar(fin)
                    } else {
                        fallar("El motor se detuvo", resultado.error.isEmpty ? "Se cerró sin decir por qué. Mira el registro." : resultado.error,
                               cambios: puntoSinRetorno ? "externo" : "ninguno", reintentar: true)
                    }
                }
            } catch {
                trabajando = false
                fallar("No se pudo empezar", error.localizedDescription, cambios: "ninguno", reintentar: false)
            }
        }
    }

    private func fallar(_ titulo: String, _ detalle: String, cambios: String, reintentar: Bool) {
        errorTitulo = titulo
        errorDetalle = detalle
        errorCambios = cambios
        puedeReintentar = reintentar && trabajo != nil
        pantalla = .error
    }

    func empezarDeNuevo() {
        pantalla = .elegir
        trabajo = nil
        volverAConsultar()
    }

    func enviarClave() {
        let valor = claveMac
        guard !valor.isEmpty, !comprobandoClave else { return }
        guard let seguir = alTenerClave else { return responderClave(valor) }
        comprobandoClave = true
        errorClave = nil
        Task {
            let valida = await Task.detached(priority: .userInitiated) { Motor.claveValida(valor) }.value
            comprobandoClave = false
            claveMac = ""
            guard alTenerClave != nil else { return } // se canceló mientras se comprobaba
            guard valida else {
                errorClave = "macOS no aceptó esa contraseña."
                return
            }
            clave = valor
            alTenerClave = nil
            mostrarClave = false
            seguir()
        }
    }

    func cancelarClave() {
        guard alTenerClave != nil else { return responderClave("") }
        alTenerClave = nil
        claveMac = ""
        errorClave = nil
        mostrarClave = false
    }

    var motivoClave: String {
        if alTenerClave == nil { return "macOS la pide para cambiar el disco de arranque. La app no la guarda." }
        return ensayo
            ? "macOS la pide para leer tus discos. No se cambia nada en ellos y la app no la guarda."
            : "macOS la pide para trabajar con tus discos. La app la recuerda hasta terminar y no la guarda."
    }

    private func responderClave(_ valor: String) {
        claveMac = ""
        errorClave = nil
        mostrarClave = false
        textoProgreso = "Cambiando el disco de arranque"
        guard let trabajo else { return }
        Task.detached(priority: .userInitiated) {
            Motor.enviarClave(valor, en: trabajo.directorio)
        }
    }

    func cancelarInstalacion() {
        guard !puntoSinRetorno, let trabajo else { return }
        cancelando = true
        textoProgreso = "Cancelando"
        FileManager.default.createFile(atPath: trabajo.directorio.appendingPathComponent("cancelar").path, contents: Data(),
                                       attributes: [.posixPermissions: 0o600])
    }

    func guardarPerfil() {
        guard let rutaPerfil else { return }
        let panel = NSSavePanel()
        panel.title = "Guardar perfil para el portátil"
        panel.nameFieldStringValue = rutaPerfil.lastPathComponent
        panel.canCreateDirectories = true
        guard panel.runModal() == .OK, let destino = panel.url else { return }
        do {
            try Data(contentsOf: rutaPerfil).write(to: destino, options: .atomic)
            mensajeAccion = "Perfil guardado."
        } catch {
            mensajeAccion = "No se pudo guardar el perfil: \(error.localizedDescription)"
        }
    }

    var carpetaTrabajo: URL? { trabajo?.directorio }

    func mostrarRegistroEnFinder() {
        guard let carpetaTrabajo else { return }
        NSWorkspace.shared.activateFileViewerSelecting([carpetaTrabajo.appendingPathComponent("registro.txt")])
    }

    func apagarMac() {
        Task {
            let hecho = await Task.detached(priority: .userInitiated) { Motor.apagarMac() }.value
            if !hecho { mensajeAccion = "No se pudo apagar desde la app. Usa el menú Apple." }
        }
    }

    private func procesar(_ evento: EventoMotor) {
        switch evento.t {
        case "fase":
            if let id = evento.id, let nuevo = evento.estado {
                fases[id] = nuevo
                if nuevo == "activa" { progreso = nil }
            }
        case "progreso":
            guard !cancelando else { return }
            progreso = evento.fraccion
            textoProgreso = evento.texto ?? textoProgreso
        case "punto_sin_retorno":
            puntoSinRetorno = true
            cancelando = false // se pulsó un instante tarde
        case "registro":
            if let linea = evento.linea {
                registro.append(linea)
                if registro.count > 3000 { registro.removeFirst(registro.count - 3000) }
            }
        case "pide" where evento.que == "clave":
            if let clave, evento.error == nil { return responderClave(clave) } // la que ya sirvió al empezar
            clave = nil
            errorClave = evento.error
            textoProgreso = "Falta tu contraseña"
            mostrarDetalles = false
            // Una hoja no se abre mientras otra se está cerrando.
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) { self.mostrarClave = self.trabajando }
        case "fin":
            recibioFin = true
            mostrarClave = false
            if evento.ok == true {
                rutaPerfil = evento.perfil.map(URL.init(fileURLWithPath:))
                pantalla = evento.ensayo == true ? .ensayado : .terminar
            } else {
                fallar(evento.titulo ?? "No se pudo completar la instalación", evento.detalle ?? "", cambios: evento.cambios ?? "ninguno",
                       reintentar: evento.reintentar ?? false)
            }
        default:
            break
        }
    }

    private static func usuarioSaneado(_ valor: String) -> String {
        let ascii = valor.folding(options: [.diacriticInsensitive, .widthInsensitive], locale: Locale(identifier: "en_US_POSIX"))
        let limpio = String(ascii.filter { $0.isASCII && ($0.isLetter || $0.isNumber || $0 == "-") }.prefix(20))
        return limpio.isEmpty ? "windows" : limpio
    }
}
