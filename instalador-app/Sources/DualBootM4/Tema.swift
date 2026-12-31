import SwiftUI

enum Tema {
    static let acento = Color(red: 0.17, green: 0.49, blue: 0.96)
    static let acentoOscuro = Color(red: 0.30, green: 0.60, blue: 1.0)
    static let radioTarjeta: CGFloat = 14
}

struct FondoInstalador: View {
    @Environment(\.colorScheme) private var colorScheme

    var body: some View {
        // Los brillos van encima del color y no al lado: así no cuentan para el tamaño de la ventana.
        (colorScheme == .dark ? Color(red: 0.075, green: 0.082, blue: 0.105) : Color(red: 0.985, green: 0.985, blue: 0.985))
            .overlay(alignment: .top) {
                brillo(colorScheme == .dark ? Color(red: 0.10, green: 0.18, blue: 0.32).opacity(0.85) : Color(red: 0.74, green: 0.85, blue: 1).opacity(0.42))
                    .frame(width: 1100, height: 520)
                    .offset(y: -300)
            }
            .overlay(alignment: .top) {
                brillo(colorScheme == .dark ? Color(red: 0.22, green: 0.14, blue: 0.24).opacity(0.60) : Color(red: 1, green: 0.88, blue: 0.80).opacity(0.38))
                    .frame(width: 760, height: 380)
                    .offset(x: 230, y: -250)
            }
            .clipped()
            .ignoresSafeArea()
            .accessibilityHidden(true)
    }

    private func brillo(_ color: Color) -> some View {
        EllipticalGradient(colors: [color, color.opacity(0)], center: .center, startRadiusFraction: 0, endRadiusFraction: 0.5)
    }
}

struct MarcaDualBoot: View {
    var size: CGFloat = 32

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: size * 0.25, style: .continuous)
                .fill(LinearGradient(colors: [Color(red: 0.11, green: 0.23, blue: 0.39), Color(red: 0.10, green: 0.13, blue: 0.24)], startPoint: .topLeading, endPoint: .bottomTrailing))
            RoundedRectangle(cornerRadius: size * 0.10, style: .continuous)
                .fill(LinearGradient(colors: [Color(red: 0.35, green: 0.69, blue: 1), Color(red: 0.54, green: 0.49, blue: 0.93)], startPoint: .topLeading, endPoint: .bottomTrailing))
                .frame(width: size * 0.29, height: size * 0.40)
                .offset(x: -size * 0.18, y: -size * 0.15)
            RoundedRectangle(cornerRadius: size * 0.10, style: .continuous)
                .fill(Color(red: 0.74, green: 0.87, blue: 1))
                .frame(width: size * 0.23, height: size * 0.31)
                .offset(x: size * 0.17, y: -size * 0.17)
            RoundedRectangle(cornerRadius: size * 0.10, style: .continuous)
                .fill(Color(red: 0.48, green: 0.61, blue: 0.91))
                .frame(width: size * 0.25, height: size * 0.30)
                .offset(x: -size * 0.16, y: size * 0.20)
            RoundedRectangle(cornerRadius: size * 0.10, style: .continuous)
                .fill(Color(red: 0.81, green: 0.69, blue: 0.96))
                .frame(width: size * 0.20, height: size * 0.24)
                .offset(x: size * 0.17, y: size * 0.19)
        }
        .frame(width: size, height: size)
        .accessibilityHidden(true)
    }
}

struct Chip: View {
    var texto: String
    var color: Color = Tema.acento

    var body: some View {
        Text(texto)
            .font(.system(size: 10, weight: .bold, design: .rounded))
            .tracking(0.45)
            .foregroundStyle(color)
            .padding(.horizontal, 8)
            .padding(.vertical, 4)
            .background(color.opacity(0.11), in: Capsule())
            .accessibilityLabel(texto)
    }
}

struct Cabecera: View {
    @ObservedObject var modelo: Modelo

    var body: some View {
        HStack(spacing: 10) {
            MarcaDualBoot(size: 32)
            Text("DualBootM4")
                .font(.system(size: 17, weight: .semibold))
                .accessibilityAddTraits(.isHeader)
            Chip(texto: "BETA " + (Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "4"))
            Spacer(minLength: 12)
            Image(systemName: "desktopcomputer")
                .font(.system(size: 19, weight: .regular))
                .foregroundStyle(.secondary)
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 2) {
                Text(modelo.estado.mac.nombre)
                    .font(.system(size: 12, weight: .semibold))
                Text(modelo.estado.mac.chip)
                    .font(.system(size: 11))
                    .foregroundStyle(.secondary)
            }
            if modelo.simulacion {
                Chip(texto: "SIMULACIÓN", color: .orange)
                    .padding(.leading, 3)
            }
        }
        .frame(height: 40)
        .accessibilityElement(children: .contain)
    }
}

struct BarraPasos: View {
    var pantalla: Pantalla

    private let labels = ["Elegir", "Disco", "Instalar", "Terminar"]

    private var pasoActual: Int {
        switch pantalla {
        case .elegir, .elegirSinISO: 0
        case .disco: 1
        case .revisar, .confirmar, .instalando, .clave, .ensayado, .error: 2
        case .terminar: 3
        }
    }

    var body: some View {
        HStack(spacing: 6) {
            ForEach(Array(labels.enumerated()), id: \.offset) { index, label in
                VStack(alignment: .leading, spacing: 5) {
                    Capsule()
                        .fill(index <= pasoActual ? Tema.acento : Color.primary.opacity(0.11))
                        .frame(height: 3)
                    Text(label)
                        .font(.system(size: 11, weight: index == pasoActual ? .semibold : .regular))
                        .foregroundStyle(index <= pasoActual ? Color.primary : Color.secondary.opacity(0.75))
                }
                .accessibilityElement(children: .combine)
                .accessibilityLabel("\(label), \(index == pasoActual ? "paso actual" : index < pasoActual ? "completado" : "pendiente")")
            }
        }
        .padding(.top, 12)
        .accessibilityElement(children: .contain)
    }
}

struct Tarjeta<Contenido: View>: View {
    var seleccionada = false
    var relleno: Color = Color.primary.opacity(0.025)
    @ViewBuilder var contenido: Contenido

    var body: some View {
        contenido
            .padding(16)
            .background(relleno, in: RoundedRectangle(cornerRadius: Tema.radioTarjeta, style: .continuous))
            .overlay {
                RoundedRectangle(cornerRadius: Tema.radioTarjeta, style: .continuous)
                    .strokeBorder(seleccionada ? Tema.acento : Color.primary.opacity(0.10), lineWidth: seleccionada ? 1.5 : 1)
            }
    }
}

/// Algo que falta o que hay que saber, con su botón si se puede arreglar desde aquí.
struct Aviso<Botones: View>: View {
    var icono: String
    var titulo: String
    var detalle: String
    var color: Color = .orange
    @ViewBuilder var botones: Botones

    var body: some View {
        HStack(spacing: 11) {
            Image(systemName: icono)
                .font(.system(size: 16))
                .foregroundStyle(color)
                .frame(width: 22)
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 3) {
                Text(titulo)
                    .font(.system(size: 12, weight: .semibold))
                Text(detalle)
                    .font(.system(size: 11))
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 6)
            botones
        }
        .padding(.horizontal, 13)
        .padding(.vertical, 9)
        .background(color.opacity(0.07), in: RoundedRectangle(cornerRadius: 11, style: .continuous))
        .overlay {
            RoundedRectangle(cornerRadius: 11, style: .continuous)
                .strokeBorder(color.opacity(0.18), lineWidth: 1)
        }
    }
}

extension Aviso where Botones == EmptyView {
    init(icono: String, titulo: String, detalle: String, color: Color = .orange) {
        self.init(icono: icono, titulo: titulo, detalle: detalle, color: color) { EmptyView() }
    }
}

/// Vuelve a mirar el Mac y sus discos, y se nota que está en ello.
struct BotonConsultar: View {
    @ObservedObject var modelo: Modelo
    var titulo: String

    var body: some View {
        HStack(spacing: 7) {
            if modelo.consultando { ProgressView().controlSize(.small) }
            Button(titulo) { modelo.volverAConsultar() }
                .buttonStyle(.bordered)
                .disabled(modelo.consultando)
        }
    }
}

struct PieAcciones: View {
    @ObservedObject var modelo: Modelo

    var body: some View {
        HStack(spacing: 10) {
            Text(nota)
                .font(.system(size: 11))
                .foregroundStyle(.secondary)
                .lineLimit(2)
                .frame(maxWidth: .infinity, alignment: .leading)
            switch modelo.pantalla {
            case .elegir, .elegirSinISO:
                Button("Continuar") { modelo.pantalla = .disco }
                    .buttonStyle(.borderedProminent)
                    .tint(Tema.acento)
                    .disabled(!modelo.macListo || modelo.iso?.apta != true)
                    .keyboardShortcut(.defaultAction)
            case .disco:
                Button("Atrás") { modelo.pantalla = .elegir }
                    .buttonStyle(.bordered)
                Button("Continuar") { modelo.pantalla = .revisar }
                    .buttonStyle(.borderedProminent)
                    .tint(Tema.acento)
                    .disabled(!modelo.puedeContinuarDisco)
                    .keyboardShortcut(.defaultAction)
            case .revisar:
                Button("Atrás") { modelo.pantalla = .disco }
                    .buttonStyle(.bordered)
                Button("Probar sin instalar") { modelo.comenzar(ensayo: true) }
                    .buttonStyle(.bordered)
                    .disabled(!modelo.puedeContinuarDisco || modelo.iso?.apta != true)
                    .help("Prepara Windows y comprueba tus discos con permiso de administrador, sin escribir en ninguno.")
                Button("Instalar…") { modelo.mostrarConfirmacion = true }
                    .buttonStyle(.borderedProminent)
                    .tint(Tema.acento)
                    .disabled(!modelo.puedeContinuarDisco || modelo.iso?.apta != true)
                    .keyboardShortcut(.defaultAction)
            case .instalando, .clave:
                if !modelo.puntoSinRetorno {
                    Button("Cancelar") { modelo.cancelarInstalacion() }
                        .buttonStyle(.bordered)
                        .disabled(!modelo.trabajando || modelo.cancelando || modelo.carpetaTrabajo == nil)
                }
            case .terminar:
                Button("Salir") { NSApplication.shared.terminate(nil) }
                    .buttonStyle(.bordered)
                Button("Apagar") { modelo.apagarMac() }
                    .buttonStyle(.borderedProminent)
                    .tint(Tema.acento)
            case .ensayado:
                Button("Volver") { modelo.pantalla = .revisar }
                    .buttonStyle(.borderedProminent)
                    .tint(Tema.acento)
                    .keyboardShortcut(.defaultAction)
            case .error:
                Button("Volver a empezar") { modelo.empezarDeNuevo() }
                    .buttonStyle(.bordered)
                if modelo.puedeReintentar {
                    Button("Reintentar") { modelo.reintentar() }
                        .buttonStyle(.borderedProminent)
                        .tint(Tema.acento)
                        .keyboardShortcut(.defaultAction)
                }
            case .confirmar:
                EmptyView()
            }
        }
        .frame(minHeight: 34)
    }

    private var nota: String {
        switch modelo.pantalla {
        case .elegir, .elegirSinISO: "Windows va en un disco externo. macOS se queda donde está."
        case .disco: modelo.discoSeleccionado == nil
            ? "Selecciona un disco. Instalar borrará todo su contenido."
            : "El disco externo elegido se borrará por completo."
        case .instalando, .clave: modelo.puntoSinRetorno ? "No apagues el Mac ni desconectes el disco." : ""
        case .revisar, .confirmar, .terminar, .ensayado, .error: ""
        }
    }
}

struct EscritorioPreview: View {
    var body: some View {
        GeometryReader { geometry in
            ZStack {
                LinearGradient(colors: [Color(red: 0.37, green: 0.58, blue: 0.92), Color(red: 0.45, green: 0.38, blue: 0.77), Color(red: 0.20, green: 0.36, blue: 0.60)], startPoint: .topLeading, endPoint: .bottomTrailing)
                Circle()
                    .fill(Color.white.opacity(0.15))
                    .frame(width: geometry.size.width * 0.72)
                    .offset(x: geometry.size.width * 0.22, y: -geometry.size.height * 0.24)
                RoundedRectangle(cornerRadius: 9, style: .continuous)
                    .fill(Color(red: 0.12, green: 0.16, blue: 0.24).opacity(0.94))
                    .overlay(alignment: .top) {
                        HStack(spacing: 4) {
                            Spacer()
                            ForEach(["minus", "square", "xmark"], id: \.self) { simbolo in
                                Image(systemName: simbolo)
                                    .font(.system(size: 6, weight: .semibold))
                                    .foregroundStyle(Color.white.opacity(0.62))
                                    .frame(width: 12)
                            }
                        }
                        .frame(height: 8)
                        .padding(.horizontal, 10)
                        .padding(.top, 9)
                    }
                    .overlay(alignment: .center) {
                        VStack(alignment: .leading, spacing: 8) {
                            RoundedRectangle(cornerRadius: 3).fill(Color.white.opacity(0.16)).frame(height: 8, alignment: .leading)
                            RoundedRectangle(cornerRadius: 3).fill(Color.white.opacity(0.10)).frame(width: geometry.size.width * 0.34, height: 6, alignment: .leading)
                            RoundedRectangle(cornerRadius: 3).fill(Color.white.opacity(0.10)).frame(width: geometry.size.width * 0.27, height: 6, alignment: .leading)
                        }
                        .padding(.horizontal, 14)
                    }
                    .frame(width: geometry.size.width * 0.70, height: geometry.size.height * 0.58)
                    .shadow(color: .black.opacity(0.24), radius: 14, y: 8)
                    .offset(y: -8)
                VStack(spacing: 0) {
                    Spacer()
                    HStack(spacing: 6) {
                        ForEach(0..<5) { index in
                            RoundedRectangle(cornerRadius: 3).fill(Color.white.opacity(index == 0 ? 0.94 : 0.60)).frame(width: 10, height: 10)
                        }
                    }
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 7)
                    .background(Color.black.opacity(0.34))
                }
            }
            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
        }
        .accessibilityLabel("Vista ilustrada de un escritorio")
    }
}
