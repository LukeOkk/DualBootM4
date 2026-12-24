import AppKit
import SwiftUI

/// Imágenes de cada pantalla para la documentación: `DBM_CAPTURAS=carpeta DualBootM4`. Dibuja las vistas de verdad en una
/// ventana que no se enseña; no hace falta permiso para grabar la pantalla.
@MainActor
enum Capturas {
    private static let pantallas: [(String, Pantalla)] = [
        ("elegir", .elegir), ("elegir-sin-iso", .elegirSinISO), ("disco", .disco), ("revisar", .revisar), ("confirmar", .confirmar),
        ("instalando", .instalando), ("clave", .clave), ("terminar", .terminar), ("ensayado", .ensayado), ("error", .error)
    ]

    static func generar(en carpeta: URL) throws {
        try FileManager.default.createDirectory(at: carpeta, withIntermediateDirectories: true)
        NSApplication.shared.setActivationPolicy(.prohibited)
        let tamaño = NSSize(width: 840, height: 680)
        for (nombre, pantalla) in pantallas {
            for (aspecto, apariencia) in [("claro", NSAppearance.Name.aqua), ("oscuro", .darkAqua)] {
                let vista = NSHostingView(rootView: ContentView(modelo: Modelo(pantallaCaptura: pantalla), modoCaptura: true))
                let ventana = VentanaNitida(contentRect: NSRect(origin: .zero, size: tamaño), styleMask: [.borderless], backing: .buffered, defer: false)
                ventana.isReleasedWhenClosed = false
                ventana.appearance = NSAppearance(named: apariencia)
                ventana.contentView = vista
                vista.frame = NSRect(origin: .zero, size: tamaño)
                vista.layoutSubtreeIfNeeded()
                RunLoop.main.run(until: Date(timeIntervalSinceNow: 0.25))
                guard let mapa = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(tamaño.width) * 2, pixelsHigh: Int(tamaño.height) * 2,
                                                  bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                                                  colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0) else {
                    throw CocoaError(.fileWriteUnknown)
                }
                mapa.size = tamaño
                vista.cacheDisplay(in: vista.bounds, to: mapa)
                guard let png = mapa.representation(using: .png, properties: [:]) else { throw CocoaError(.fileWriteUnknown) }
                try png.write(to: carpeta.appendingPathComponent("\(aspecto)-\(nombre).png"))
                ventana.close()
            }
        }
    }
}

/// Dibuja al doble aunque la pantalla de este Mac no sea Retina, y con los botones como en una ventana activa.
private final class VentanaNitida: NSWindow {
    override var backingScaleFactor: CGFloat { 2 }
    override var isKeyWindow: Bool { true }
    override var isMainWindow: Bool { true }
}
