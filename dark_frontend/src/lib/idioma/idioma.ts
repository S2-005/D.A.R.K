/** Idioma de conversación que publica el Núcleo (lo decide `dark_python/centro/idiomas.py`). */
export type Idioma = "es" | "en" | "ur";

export function normalizarIdioma(valor: unknown): Idioma {
  return valor === "en" || valor === "ur" ? valor : "es";
}

export function direccion(idioma: Idioma): "ltr" | "rtl" {
  return idioma === "ur" ? "rtl" : "ltr";
}

/** Frases del primer arranque: español → [inglés, urdu]. Lo que no esté sale en español. */
const FRASES: Record<string, [string, string]> = {
  "Se cortó la conexión con mi núcleo y la estoy recuperando. Lo que haya escrito sigue aquí.": [
    "The connection with my core dropped and I am restoring it. What you typed is still here.",
    "میرے مرکز سے رابطہ ٹوٹ گیا ہے اور میں اسے بحال کر رہا ہوں۔ آپ کا لکھا ہوا محفوظ ہے۔",
  ],
  "Primer arranque": [
    "First start",
    "پہلی بار آغاز",
  ],
  "Salir del asistente": [
    "Leave the assistant",
    "اسسٹنٹ سے باہر نکلیں",
  ],
  "PASO {0} DE {1}": [
    "STEP {0} OF {1}",
    "مرحلہ {0} از {1}",
  ],
  "Atrás": [
    "Back",
    "پیچھے",
  ],
  "Más tarde": [
    "Later",
    "بعد میں",
  ],
  "Omitir este paso": [
    "Skip this step",
    "یہ مرحلہ چھوڑیں",
  ],
  "Terminar": [
    "Finish",
    "مکمل کریں",
  ],
  "Comenzar": [
    "Begin",
    "شروع کریں",
  ],
  "Siguiente": [
    "Next",
    "اگلا",
  ],
  "Bienvenida": [
    "Welcome",
    "خوش آمدید",
  ],
  "Su equipo": [
    "Your computer",
    "آپ کا کمپیوٹر",
  ],
  "¿Cómo desea configurarme?": [
    "How would you like to set me up?",
    "آپ مجھے کیسے ترتیب دینا چاہیں گے؟",
  ],
  "Una prueba antes de terminar": [
    "A test before finishing",
    "ختم کرنے سے پہلے ایک آزمائش",
  ],
  "Qué puedo hacer en su equipo": [
    "What I can do on your computer",
    "میں آپ کے کمپیوٹر پر کیا کر سکتا ہوں",
  ],
  "Condiciones aceptadas: versión {0}": [
    "Terms accepted: version {0}",
    "قبول شدہ شرائط: ورژن {0}",
  ],
  " · el {0}": [
    " · on {0}",
    " · بتاریخ {0}",
  ],
  "Condiciones: sin registro (instalación de desarrollo)": [
    "Terms: no record (development installation)",
    "شرائط: کوئی ریکارڈ نہیں (ڈویلپمنٹ انسٹالیشن)",
  ],
  "Canal Usuario · {0}": [
    "User channel · {0}",
    "صارف چینل · {0}",
  ],
  "No pude leer su equipo.": [
    "I could not read your computer.",
    "میں آپ کے کمپیوٹر کی معلومات نہ پڑھ سکا۔",
  ],
  "Memoria (RAM)": [
    "Memory (RAM)",
    "میموری (RAM)",
  ],
  "Espacio libre para modelos": [
    "Free space for models",
    "ماڈلز کے لیے خالی جگہ",
  ],
  "Tarjeta gráfica (VRAM)": [
    "Graphics card (VRAM)",
    "گرافکس کارڈ (VRAM)",
  ],
  "Perfil recomendado": [
    "Recommended profile",
    "تجویز کردہ درجہ",
  ],
  "Responde. Modelos instalados: {0}": [
    "Responding. Installed models: {0}",
    "جواب دے رہا ہے۔ انسٹال شدہ ماڈلز: {0}",
  ],
  "Responde, pero no tiene modelos instalados.": [
    "Responding, but it has no models installed.",
    "جواب دے رہا ہے، لیکن کوئی ماڈل انسٹال نہیں۔",
  ],
  "No responde. Ábralo si lo tiene, o instálelo desde ollama.com para usar modelos en su equipo.": [
    "Not responding. Open it if you have it, or install it from ollama.com to use models on your computer.",
    "جواب نہیں دے رہا۔ اگر موجود ہے تو کھولیں، یا اپنے کمپیوٹر پر ماڈلز استعمال کرنے کے لیے ollama.com سے انسٹال کریں۔",
  ],
  "Ruta": [
    "Path",
    "طریقہ",
  ],
  "Ruta rápida": [
    "Quick path",
    "فوری طریقہ",
  ],
  "Un paso": [
    "One step",
    "ایک مرحلہ",
  ],
  "Elija con qué pienso y mi voz. Lo demás se refina después.": [
    "Choose what I think with and my voice. The rest can be refined later.",
    "چنیں کہ میں کس سے سوچوں اور میری آواز کیا ہو۔ باقی بعد میں درست کیا جا سکتا ہے۔",
  ],
  "Ruta personalizada": [
    "Custom path",
    "اپنی مرضی کا طریقہ",
  ],
  "Menú por menú": [
    "Menu by menu",
    "ایک ایک مینو",
  ],
  "Todos mis ajustes: claves, modelos, voces, escucha, cámara, trato, gestos, memoria y privacidad.": [
    "All my settings: keys, models, voices, listening, camera, form of address, gestures, memory and privacy.",
    "میری تمام ترتیبات: کلیدیں، ماڈلز، آوازیں، سماعت، کیمرا، مخاطب کرنے کا انداز، اشارے، یادداشت اور رازداری۔",
  ],
  "Con «Siguiente» lo llevo por cada menú.": [
    "With “Next” I will take you through each menu.",
    "«اگلا» دبانے پر میں آپ کو ہر مینو سے گزاروں گا۔",
  ],
  "Todavía no tengo un modelo con el que pensar. Con «Siguiente» elegimos uno y después mi voz.": [
    "I do not have a model to think with yet. With “Next” we will choose one and then my voice.",
    "میرے پاس ابھی سوچنے کے لیے کوئی ماڈل نہیں۔ «اگلا» دبا کر پہلے ماڈل اور پھر میری آواز چنیں گے۔",
  ],
  "Falta · {0}": [
    "Missing · {0}",
    "کمی · {0}",
  ],
  "Tenga en cuenta · {0}": [
    "Keep in mind · {0}",
    "خیال رہے · {0}",
  ],
  "Entiendo que D.A.R.K. enviará lo que escribo y lo que él diga a mis proveedores y los usará automáticamente, también como respaldo.": [
    "I understand that D.A.R.K. will send what I write and what it says to my providers and will use them automatically, also as a backup.",
    "میں سمجھتا ہوں کہ D.A.R.K. میری تحریر اور اپنے جوابات میرے فراہم کنندگان کو بھیجے گا اور انہیں خودکار طور پر، متبادل کے طور پر بھی، استعمال کرے گا۔",
  ],
  "Usar esta opción": [
    "Use this option",
    "یہ اختیار استعمال کریں",
  ],
  "sin probar": [
    "not tested",
    "آزمایا نہیں گیا",
  ],
  "probando…": [
    "testing…",
    "آزمائش جاری…",
  ],
  "funciona": [
    "works",
    "کام کر رہا ہے",
  ],
  "falló": [
    "failed",
    "ناکام",
  ],
  "Todavía no eligió ningún modelo ni voz, así que no hay nada que probar. Puede continuar y hacerlo después desde el Centro.": [
    "You have not chosen any model or voice yet, so there is nothing to test. You can continue and do it later from the control centre.",
    "آپ نے ابھی کوئی ماڈل یا آواز نہیں چنی، اس لیے آزمانے کو کچھ نہیں۔ آپ آگے بڑھ سکتے ہیں اور بعد میں مرکزِ ترتیبات سے یہ کر سکتے ہیں۔",
  ],
  "Probar": [
    "Test",
    "آزمائیں",
  ],
  "Pruebe la voz elegida antes de terminar (o use «Omitir este paso»).": [
    "Try the chosen voice before finishing (or use “Skip this step”).",
    "ختم کرنے سے پہلے منتخب آواز آزما لیں (یا «یہ مرحلہ چھوڑیں» استعمال کریں)۔",
  ],
};

export function traducir(es: string, idioma: Idioma, ...datos: (string | number)[]): string {
  const otra = idioma === "es" ? undefined : FRASES[es]?.[idioma === "en" ? 0 : 1];
  // La marca RLM mantiene de derecha a izquierda una frase urdu que empiece por un nombre latino.
  const frase = otra && idioma === "ur" ? `\u200f${otra}` : (otra ?? es);
  return frase.replace(/\{(\d)\}/g, (hueco, i) => String(datos[Number(i)] ?? hueco));
}

/** La frase en el idioma que la interfaz está mostrando (lo fija `routes/index.tsx`). */
export function tr(es: string, ...datos: (string | number)[]): string {
  return traducir(es, normalizarIdioma(document.documentElement.lang), ...datos);
}
