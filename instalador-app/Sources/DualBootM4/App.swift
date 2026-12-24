import AppKit
import Darwin
import SwiftUI

/// Mientras instala, la app no se deja cerrar: ni con ⌘Q ni desde el Dock.
@MainActor
final class Delegado: NSObject, NSApplicationDelegate {
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard Modelo.actual?.trabajando == true else { return .terminateNow }
        NSSound.beep()
        return .terminateCancel
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

struct DualBootM4App: App {
    @NSApplicationDelegateAdaptor(Delegado.self) private var delegado
    @StateObject private var modelo: Modelo

    init() {
        _modelo = StateObject(wrappedValue: Modelo())
    }

    var body: some Scene {
        Window("DualBootM4", id: "principal") {
            ContentView(modelo: modelo)
        }
        .defaultSize(width: 840, height: 680)
        .windowResizability(.contentMinSize)
        .commands {
            CommandGroup(replacing: .appTermination) {
                Button("Salir de DualBootM4") {
                    if !modelo.trabajando { NSApplication.shared.terminate(nil) }
                }
                .disabled(modelo.trabajando)
            }
            CommandGroup(replacing: .help) {
                Button("Página del proyecto") {
                    NSWorkspace.shared.open(URL(string: "https://github.com/LukeOkk/DualBootM4")!)
                }
            }
            CommandGroup(replacing: .appInfo) {
                Button("Acerca de DualBootM4") {
                    let alert = NSAlert()
                    alert.messageText = "DualBootM4"
                    alert.informativeText = "Usa piezas de Aurora Silicon: aura (GPL-2.0) y Glass (MIT). Las licencias van en el zip. "
                        + "Proyecto independiente, sin relación con Apple ni con Microsoft."
                    alert.addButton(withTitle: "Cerrar")
                    alert.runModal()
                }
            }
        }
    }
}

@main
struct DualBootM4Entry {
    @MainActor
    static func main() {
        if let output = ProcessInfo.processInfo.environment["DBM_CAPTURAS"], !output.isEmpty {
            do {
                try Capturas.generar(en: URL(fileURLWithPath: output, isDirectory: true))
                Darwin.exit(EXIT_SUCCESS)
            } catch {
                fputs("No se pudieron generar las capturas: \(error.localizedDescription)\n", stderr)
                Darwin.exit(EXIT_FAILURE)
            }
        }
        DualBootM4App.main()
    }
}

struct ContentView: View {
    @ObservedObject var modelo: Modelo
    var modoCaptura = false
    @Environment(\.accessibilityReduceMotion) private var reducirMovimiento

    var body: some View {
        ZStack {
            FondoInstalador()
            VStack(alignment: .leading, spacing: 0) {
                Cabecera(modelo: modelo)
                BarraPasos(pantalla: modelo.pantalla)
                Group {
                    switch modelo.pantalla {
                    case .elegir, .elegirSinISO:
                        ElegirView(modelo: modelo)
                    case .disco:
                        DiscoView(modelo: modelo)
                    case .revisar, .confirmar:
                        RevisarView(modelo: modelo)
                    case .instalando, .clave:
                        InstalandoView(modelo: modelo)
                    case .terminar:
                        TerminarView(modelo: modelo)
                    case .ensayado:
                        EnsayadoView()
                    case .error:
                        ErrorView(modelo: modelo)
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
                .padding(.top, 20)
                PieAcciones(modelo: modelo)
                    .padding(.top, 14)
            }
            .padding(.horizontal, 40)
            .padding(.top, 27)
            .padding(.bottom, 24)
            .frame(minWidth: 800, minHeight: 580)
            .background {
                if !modoCaptura {
                    GuardarVentana(modelo: modelo)
                        .frame(width: 0, height: 0)
                }
            }
            if modoCaptura && modelo.pantalla == .confirmar {
                CapaModal {
                    HojaConfirmacion(modelo: modelo, enCaptura: true)
                }
            }
            if modoCaptura && modelo.pantalla == .clave {
                CapaModal {
                    HojaClave(modelo: modelo, enCaptura: true)
                }
            }
        }
        .animation(reducirMovimiento ? nil : .easeInOut(duration: 0.18), value: modelo.pantalla)
        .onExitCommand {
            if modelo.trabajando { NSSound.beep() }
        }
        .task {
            if !modoCaptura { await modelo.cargarEstado() }
        }
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.didBecomeActiveNotification)) { _ in
            modelo.miraPermiso()
        }
        .sheet(isPresented: $modelo.mostrarConfirmacion) {
            HojaConfirmacion(modelo: modelo, enCaptura: false)
                .padding(22)
                .frame(width: 460)
        }
        .sheet(isPresented: $modelo.mostrarDetalles) {
            HojaDetalles(modelo: modelo)
                .frame(width: 620, height: 460)
        }
        .sheet(isPresented: $modelo.mostrarClave) {
            HojaClave(modelo: modelo, enCaptura: false)
                .padding(22)
                .frame(width: 460)
                .interactiveDismissDisabled()
        }
    }
}

struct GuardarVentana: NSViewRepresentable {
    @ObservedObject var modelo: Modelo

    func makeCoordinator() -> CoordinadorVentana {
        CoordinadorVentana(modelo: modelo)
    }

    func makeNSView(context: Context) -> NSView {
        let view = NSView(frame: .zero)
        DispatchQueue.main.async {
            if let window = view.window { context.coordinator.conectar(window) }
        }
        return view
    }

    func updateNSView(_ view: NSView, context: Context) {
        context.coordinator.modelo = modelo
        DispatchQueue.main.async {
            if let window = view.window { context.coordinator.conectar(window) }
        }
    }
}

@MainActor
final class CoordinadorVentana: NSObject, NSWindowDelegate {
    weak var modelo: Modelo?
    private weak var ventana: NSWindow?
    nonisolated(unsafe) private var delegadoAnterior: (any NSWindowDelegate)?

    init(modelo: Modelo) {
        self.modelo = modelo
    }

    func conectar(_ window: NSWindow) {
        guard ventana !== window else { return }
        ventana = window
        if let current = window.delegate, current !== self {
            delegadoAnterior = current
        }
        window.delegate = self
    }

    func windowShouldClose(_ sender: NSWindow) -> Bool {
        if modelo?.trabajando == true {
            NSSound.beep()
            return false
        }
        return delegadoAnterior?.windowShouldClose?(sender) ?? true
    }

    override func responds(to selector: Selector!) -> Bool {
        super.responds(to: selector) || (delegadoAnterior?.responds(to: selector) ?? false)
    }

    override func forwardingTarget(for selector: Selector!) -> Any? {
        if delegadoAnterior?.responds(to: selector) == true { return delegadoAnterior }
        return super.forwardingTarget(for: selector)
    }
}

struct CapaModal<Contenido: View>: View {
    @ViewBuilder var contenido: Contenido

    var body: some View {
        ZStack {
            Color.black.opacity(0.34).ignoresSafeArea()
            contenido
                .padding(22)
                .frame(width: 460)
                .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
                .overlay {
                    RoundedRectangle(cornerRadius: 18, style: .continuous)
                        .strokeBorder(Color.primary.opacity(0.12), lineWidth: 1)
                }
                .shadow(color: .black.opacity(0.22), radius: 26, y: 12)
        }
        .accessibilityAddTraits(.isModal)
    }
}
