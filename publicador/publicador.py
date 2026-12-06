# -*- coding: utf-8 -*-
"""
PUBLICADOR DE REELS PARA PERFIL DE FACEBOOK
-------------------------------------------
Carpetas (se crean solas al lado de este archivo):
  publicar/     -> pon aqui cada video .mp4 con un .txt del MISMO nombre
  publicados/   -> aqui se mueven cuando ya salieron
  errores/      -> aqui van si fallaron (con captura .png)

Formato del .txt  (ej: TRAMPA.txt para TRAMPA.mp4):
  HORA: 2026-12-06 19:15        <- opcional. Sin esta linea = publica ya
  70 ratas cayeron en un pozo... (todo lo demas es el texto del Reel)

Uso:
  python publicador.py login     -> abre Facebook para iniciar sesion (solo la 1ra vez)
  python publicador.py           -> revisa la carpeta cada minuto y publica a su hora
  python publicador.py una       -> publica lo que este listo y se cierra
"""
import sys, time, shutil, datetime, pathlib, re, traceback
from playwright.sync_api import sync_playwright

BASE = pathlib.Path(__file__).resolve().parent
COLA, HECHO, MAL = BASE / "publicar", BASE / "publicados", BASE / "errores"
PERFIL = BASE / "fb_sesion"          # aqui se guarda tu sesion de Facebook
for d in (COLA, HECHO, MAL):
    d.mkdir(exist_ok=True)

SIGUIENTE = ["Siguiente", "Next"]
PUBLICAR = ["Publicar", "Publish", "Compartir", "Share", "Compartir ahora", "Share now"]


def log(*a):
    print(datetime.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def abrir(p):
    args = dict(user_data_dir=str(PERFIL), headless=False, viewport={"width": 1280, "height": 900},
                locale="es-ES")
    try:
        return p.chromium.launch_persistent_context(channel="chrome", **args)
    except Exception:
        return p.chromium.launch_persistent_context(**args)


def leer_txt(video):
    txt = video.with_suffix(".txt")
    hora, lineas = None, []
    if txt.exists():
        for l in txt.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*HORA\s*:\s*(\d{4}-\d{2}-\d{2}\s+\d{1,2}:\d{2})", l, re.I)
            if m and hora is None:
                hora = datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M")
            else:
                lineas.append(l)
    return hora, "\n".join(lineas).strip(), txt


def click_boton(page, nombres, espera=20):
    fin = time.time() + espera
    while time.time() < fin:
        for n in nombres:
            b = page.get_by_role("button", name=n, exact=True)
            for i in range(b.count()):
                el = b.nth(i)
                try:
                    if el.is_visible() and el.get_attribute("aria-disabled") != "true":
                        el.click()
                        return n
                except Exception:
                    pass
        time.sleep(1)
    return None


def publicar_reel(page, video, texto):
    log("Abriendo creador de Reels...")
    page.goto("https://www.facebook.com/reels/create", wait_until="domcontentloaded")
    page.wait_for_timeout(4000)
    if "login" in page.url:
        raise RuntimeError("No hay sesion de Facebook. Corre: python publicador.py login")

    page.locator("input[type=file]").first.wait_for(state="attached", timeout=30000)
    page.locator("input[type=file]").first.set_input_files(str(video))
    log("Video cargado, esperando que Facebook lo procese...")
    page.wait_for_timeout(8000)

    # Pasar las pantallas de "Siguiente" hasta que aparezca la caja de texto
    caja = page.locator("div[contenteditable=true][role=textbox]")
    for _ in range(4):
        if caja.count() and caja.first.is_visible():
            break
        if not click_boton(page, SIGUIENTE, espera=60):
            break
        page.wait_for_timeout(3000)

    if texto:
        caja.first.wait_for(state="visible", timeout=30000)
        caja.first.click()
        page.keyboard.insert_text(texto)
        page.wait_for_timeout(1500)

    log("Publicando...")
    if not click_boton(page, PUBLICAR, espera=180):   # espera a que termine de subir
        raise RuntimeError("No encontre el boton Publicar")
    page.wait_for_timeout(20000)   # dejar que termine
    log("Listo:", video.name)


def pendientes():
    ahora = datetime.datetime.now()
    out = []
    for v in sorted(COLA.glob("*.mp4")):
        hora, texto, txt = leer_txt(v)
        if hora is None or hora <= ahora:
            out.append((v, texto, txt))
        else:
            log(f"Esperando: {v.name} sale {hora:%Y-%m-%d %H:%M}")
    return out


def mover(archivos, destino):
    for f in archivos:
        if f.exists():
            shutil.move(str(f), str(destino / f.name))


def ronda(p):
    lista = pendientes()
    if not lista:
        return
    ctx = abrir(p)
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    try:
        for v, texto, txt in lista:
            try:
                publicar_reel(page, v, texto)
                mover([v, txt], HECHO)
            except Exception as e:
                log("ERROR con", v.name, "->", e)
                traceback.print_exc()
                try:
                    page.screenshot(path=str(MAL / (v.stem + "_error.png")))
                except Exception:
                    pass
                mover([v, txt], MAL)
    finally:
        ctx.close()


def main():
    modo = sys.argv[1] if len(sys.argv) > 1 else "vigilar"
    with sync_playwright() as p:
        if modo == "login":
            ctx = abrir(p)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto("https://www.facebook.com/")
            input("Inicia sesion en Facebook en la ventana y luego presiona ENTER aqui...")
            ctx.close()
            log("Sesion guardada.")
        elif modo == "una":
            ronda(p)
        else:
            log("Vigilando la carpeta 'publicar' cada minuto. Ctrl+C para parar.")
            while True:
                try:
                    ronda(p)
                except Exception as e:
                    log("Error en ronda:", e)
                time.sleep(60)


if __name__ == "__main__":
    main()
