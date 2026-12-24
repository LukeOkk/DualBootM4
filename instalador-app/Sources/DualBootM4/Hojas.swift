import SwiftUI

struct HojaConfirmacion: View {
    @ObservedObject var modelo: Modelo
    var enCaptura: Bool
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        VStack(alignment: .leading, spacing: 13) {
            Text(titulo)
                .font(.system(size: 19, weight: .semibold))
                .accessibilityAddTraits(.isHeader)
            Text("Se pierde todo lo que hay en ese disco y no se puede deshacer.")
                .font(.system(size: 13))
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            HStack(spacing: 9) {
                Spacer()
                Button("Cancelar") { cancelar() }
                    .buttonStyle(.bordered)
                    .keyboardShortcut(.defaultAction)
                Button("Borrar e instalar", role: .destructive) {
                    if enCaptura {
                        modelo.pantalla = .instalando
                    } else {
                        modelo.comenzar(ensayo: false)
                    }
                }
                .buttonStyle(.borderedProminent)
                .tint(.red)
            }
            .padding(.top, 3)
        }
        .onExitCommand { cancelar() }
        .accessibilityAddTraits(.isModal)
    }

    private func cancelar() {
        if enCaptura {
            modelo.pantalla = .revisar
        } else {
            dismiss()
        }
    }

    private var titulo: String {
        guard let disco = modelo.discoSeleccionado else { return "¿Borrar el disco?" }
        return "¿Borrar \(disco.modelo) (\(disco.tamaño))?"
    }
}

struct HojaClave: View {
    @ObservedObject var modelo: Modelo
    var enCaptura: Bool
    @FocusState private var escribiendo: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 13) {
            Text("Contraseña de tu Mac")
                .font(.system(size: 19, weight: .semibold))
                .accessibilityAddTraits(.isHeader)
            Text(modelo.motivoClave)
                .font(.system(size: 12))
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            SecureField("Contraseña", text: $modelo.claveMac)
                .textFieldStyle(.roundedBorder)
                .accessibilityLabel("Contraseña de tu Mac")
                .focused($escribiendo)
                .disabled(modelo.comprobandoClave)
                .onSubmit { continuar() }
            if let error = modelo.errorClave {
                Text(error)
                    .font(.system(size: 11))
                    .foregroundStyle(.red)
                    .fixedSize(horizontal: false, vertical: true)
            }
            HStack(spacing: 9) {
                Spacer()
                if modelo.comprobandoClave { ProgressView().controlSize(.small) }
                Button("Cancelar") { cancelar() }
                    .buttonStyle(.bordered)
                    .keyboardShortcut(.cancelAction)
                Button("Continuar") { continuar() }
                    .buttonStyle(.borderedProminent)
                    .tint(Tema.acento)
                    .disabled(!enCaptura && (modelo.claveMac.isEmpty || modelo.comprobandoClave))
                    .keyboardShortcut(.defaultAction)
            }
            .padding(.top, 3)
        }
        .onAppear { escribiendo = true }
        .onChange(of: modelo.comprobandoClave) { _, comprobando in
            if !comprobando { escribiendo = true }
        }
        .onExitCommand { cancelar() }
        .accessibilityAddTraits(.isModal)
    }

    private func continuar() {
        if enCaptura {
            modelo.claveMac = ""
            modelo.pantalla = .instalando
        } else {
            modelo.enviarClave()
        }
    }

    private func cancelar() {
        if enCaptura {
            modelo.claveMac = ""
            modelo.pantalla = .instalando
        } else {
            modelo.cancelarClave()
        }
    }
}
