/** Idioma de conversación que publica el Núcleo (lo decide `dark_python/centro/idiomas.py`). */
export type Idioma = "es" | "en" | "ur";

export function normalizarIdioma(valor: unknown): Idioma {
  return valor === "en" || valor === "ur" ? valor : "es";
}

export function direccion(idioma: Idioma): "ltr" | "rtl" {
  return idioma === "ur" ? "rtl" : "ltr";
}
