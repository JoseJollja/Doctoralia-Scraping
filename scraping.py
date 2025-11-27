import os
import re
import json
import time
import logging
import unicodedata
from datetime import datetime, timedelta
from enum import Enum

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys
from selenium.common.exceptions import (
    TimeoutException,
    StaleElementReferenceException,
    NoSuchElementException,
)

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s"
)


class DoctoraLiascraping:
    LISTA_RESULTADOS_XPATH = (
        "/html/body/div[2]/div[3]/main/div[2]/div[1]/div[3]/div[3]/ul"
    )
    PERFIL_NOMBRE_XPATH = "/html/body/div[5]/div[3]/main/div[2]/div[1]/div[1]/section[1]/div/div/div[1]/div/div[2]/div[1]/h1/div/span[2]"
    CARD_ADDRESS_REL_XPATH = (
        ".//div/div/div/div[1]/div[2]/div[2]/div[1]/div[2]/p[1]/span[1]"
    )
    BTN_PHONE_XPATH = "/html/body/div[5]/div[3]/main/div[2]/div[1]/div[1]/section[3]/div/div[2]/section[2]/div[2]/div/section[3]/div/div[1]/button/u"
    POPUP_PHONE_XPATH = "/html/body/div[5]/div[3]/main/div[2]/div[1]/div[1]/section[3]/div/div[2]/section[1]/div[2]/div/section[3]/div/div[2]/div/div/div[2]/div/div[1]/div/div/div/a/b"
    BTN_PHONE_CLOSE_XPATH = "/html/body/div[5]/div[3]/main/div[2]/div[1]/div[1]/section[3]/div/div[2]/section[1]/div[2]/div/section[3]/div/div[2]/div/div/div[1]/button"
    POPUP_PHONE_REL_XPATH = (
        "//div[contains(@class,'modal') or contains(@class,'phone')]/div//a/b"
    )
    BTN_PHONE_CLOSE_REL_XPATH = (
        "//button[contains(@class,'modal__close') or contains(@aria-label,'Cerrar')]"
    )
    BTN_MOSTRAR_HORARIOS_XPATHS = [
        "/html/body/div[4]/div[3]/main/div[2]/div[1]/div[2]/div[1]/div/div/div/div/div[2]/div[2]/div[2]/button",
        "/html/body/div[5]/div[3]/main/div[2]/div[1]/div[2]/div[1]/div/div/div/div/div[2]/div[2]/div[2]/button",
    ]
    BTN_VER_PRECIOS_XPATH = "//*[@id='profile-pricing']/div/div/ul/button"
    PRICING_CONTAINER_XPATH = "//*[@id='profile-pricing']/div/div"
    PRICING_LIST_XPATH = "//*[@id='profile-pricing']/div/div/ul"
    BTN_SIGUIENTE_SEMANA_XPATH = "/html/body/div[5]/div[3]/main/div[2]/div[1]/div[2]/div[1]/div/div/div/div/div[2]/div[2]/div[1]/button[2]"
    CALENDARIO_CONTENEDOR_XPATHS = [
        "/html/body/div[5]/div[3]/main/div[2]/div[1]/div[2]/div[1]/div/div/div/div/div[2]/div[2]/div[1]/div/div[2]/div",
        "/html/body/div[4]/div[3]/main/div[2]/div[1]/div[2]/div[1]/div/div/div/div/div[2]/div[2]/div[1]/div/div[2]/div",
        "/html/body/div[5]/div[3]/main/div[2]/div[1]/div[2]/div[1]/div/div/div/div/div[2]/div[2]/div[1]/div/div",
    ]
    SLOT_DURATION_MINUTES = 30
    WEEK_LOOKAHEAD_DAYS = 6
    MAX_CALENDAR_ADVANCES = 2
    DEFAULT_TREATMENT_DURATION = 30
    MONTH_MAP = {
        "ene": 1,
        "enero": 1,
        "feb": 2,
        "febrero": 2,
        "mar": 3,
        "marzo": 3,
        "abr": 4,
        "abril": 4,
        "may": 5,
        "mayo": 5,
        "jun": 6,
        "junio": 6,
        "jul": 7,
        "julio": 7,
        "ago": 8,
        "agosto": 8,
        "sep": 9,
        "sept": 9,
        "septiembre": 9,
        "set": 9,
        "setiembre": 9,
        "oct": 10,
        "octubre": 10,
        "nov": 11,
        "noviembre": 11,
        "dic": 12,
        "diciembre": 12,
    }

    def __init__(self):
        logging.info("Inicializando opciones de Chrome")
        self.options = Options()
        self.options.add_argument(
            "--headless=new"
        )  # comentar si se quiere ver el navegador
        self.options.add_argument("--no-sandbox")
        self.options.add_argument("--disable-dev-shm-usage")
        self.options.add_argument("--window-size=1920,1080")
        self.options.add_argument("--disable-gpu")
        self.options.add_argument("--log-level=3")

        self.ciudad_actual = ""
        self.especialidad_actual = ""

    def _slugify(self, texto):
        return (
            re.sub(r"[^a-z0-9]+", "_", texto.lower()).strip("_")
            if texto
            else "doctoralia"
        )

    def ejecutar_consultas(self, consultas, max_items=10):
        perfiles_totales = []
        disponibilidad_total = []
        tratamientos_totales = []

        for consulta in consultas:
            especialidad = consulta.get("especialidad", "")
            provincias = consulta.get("provincias", "")
            limite = consulta.get("max_items", max_items)

            perfiles, disponibilidad, tratamientos = self.abrir_portal(
                especialidad=especialidad, provincias=provincias, max_items=limite
            )

            offset = len(perfiles_totales)
            perfiles_totales.extend(perfiles)

            for bloque in disponibilidad:
                bloque["doctorIndex"] += offset
                disponibilidad_total.append(bloque)

            for bloque in tratamientos:
                bloque["doctorIndex"] += offset
                tratamientos_totales.append(bloque)

        self.guardar_en_json(perfiles_totales, "doctoralia_profiles.json")
        self.guardar_disponibilidad(
            disponibilidad_total, "doctoralia_availability.json"
        )
        self.guardar_tratamientos(tratamientos_totales, "doctoralia_treatments.json")
        return perfiles_totales, disponibilidad_total, tratamientos_totales

    def abrir_portal(self, especialidad: str, provincias: str, max_items: int = 10):

        logging.info("Abriendo portal Doctoralia")
        self.ciudad_actual = provincias
        self.especialidad_actual = especialidad

        driver = webdriver.Chrome(options=self.options)
        driver.set_window_size(1920, 1080)
        driver.get("https://www.doctoralia.pe/")

        logging.info("Ingresando especialidad: %s", especialidad)
        especialidad_input = self._wait_clickable(
            driver,
            (
                By.XPATH,
                "/html/body/main/section[1]/div[2]/div/div/div[1]/div/div[1]/div/div/div/div[1]/div/div[1]/div/div/input",
            ),
        )
        especialidad_input.clear()
        especialidad_input.send_keys(especialidad)
        time.sleep(1.5)
        especialidad_input.send_keys(Keys.ENTER)

        provincia_input = self._wait_clickable(
            driver,
            (
                By.XPATH,
                "/html/body/main/section[1]/div[2]/div/div/div[1]/div/div[1]/div/div/div/div[2]/div/div[1]/div/div/input",
            ),
        )
        provincia_input.clear()
        provincia_input.send_keys(provincias)
        time.sleep(1.2)
        provincia_input.send_keys(Keys.ENTER)

        boton_buscar = self._wait_clickable(
            driver,
            (
                By.XPATH,
                "/html/body/main/section[1]/div[2]/div/div/div[1]/div/div[1]/div/div/div/div[3]/button",
            ),
        )
        boton_buscar.click()
        time.sleep(0.9)
        try:
            return self.obtener_perfiles(driver, max_items=max_items)
        finally:
            logging.info("Cerrando driver principal")
            driver.quit()

    def obtener_perfiles(self, driver, max_items: int = 10):
        registros = self._recopilar_urls(driver, max_items)
        resultados = []
        disponibilidad = []
        tratamientos = []

        for idx, registro in enumerate(registros, start=1):
            url = registro["url"]
            direccion_card = registro["address"]
            driver.get(url)
            try:
                self._esperar_perfil(driver)
                perfil, servicios = self._extraer_datos_perfil(driver)
                perfil["address"] = direccion_card or perfil["address"]
                resultados.append(perfil)
                doctor_index = len(resultados) - 1
                disponibilidad.append(
                    {
                        "doctorIndex": doctor_index,
                        "availabilitySlots": self._extraer_disponibilidad(driver),
                    }
                )
                tratamientos.append(
                    {"doctorIndex": doctor_index, "treatments": servicios}
                )

            except TimeoutException:
                logging.warning("No se pudo cargar el perfil #%d", idx)
            finally:
                logging.info("Regresando a la lista de resultados")
                driver.back()
                self._esperar_lista(driver)
                time.sleep(1)

        return resultados, disponibilidad, tratamientos

    def _mostrar_horarios_semana(self, driver):
        mostrado = False
        for xpath in self.BTN_MOSTRAR_HORARIOS_XPATHS:
            if self._click_js(driver, (By.XPATH, xpath)):
                mostrado = True
                break
        if not mostrado:
            logging.warning("No se pudo presionar 'Mostrar todos los horarios'")
        self._obtener_contenedor_calendario(driver)

    def _obtener_contenedor_calendario(self, driver):
        for xpath in self.CALENDARIO_CONTENEDOR_XPATHS:
            contenedor = self._safe_element(driver, (By.XPATH, xpath), timeout=5)
            if contenedor:
                return contenedor
        logging.warning("No se encontró el contenedor del calendario")
        return None

    def _calendario_tiene_semana(self, driver):
        contenedor = self._obtener_contenedor_calendario(driver)
        if not contenedor:
            return False
        dias = contenedor.find_elements(By.CSS_SELECTOR, ".calendar-day")
        return len(dias) >= 7

    def _esperar_lista(self, driver, timeout=10):
        return WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((By.XPATH, self.LISTA_RESULTADOS_XPATH))
        )

    def _esperar_perfil(self, driver, timeout=10):
        WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((By.XPATH, self.PERFIL_NOMBRE_XPATH))
        )

    def _extraer_datos_perfil(self, driver):
        ciudad = self.ciudad_actual

        nombre = self._safe_text(driver, (By.XPATH, self.PERFIL_NOMBRE_XPATH))
        especialidad = self._safe_text(
            driver,
            (
                By.XPATH,
                "/html/body/div[5]/div[3]/main/div[2]/div[1]/div[1]/section[1]/div/div/div[1]/div/div[2]/h2/span/span[1]/a",
            ),
        )
        driver.execute_script("window.scrollBy(0, 1000);")
        anchor = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.XPATH, "//*[@id='profile-info']"))
        )
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", anchor)
        driver.execute_script("arguments[0].click();", anchor)
        telefono = self._extraer_telefono(driver)
        tratamientos = self._extraer_tratamientos(driver)
        self._mostrar_horarios_semana(driver)

        rating_el = self._safe_element(
            driver,
            (
                By.CSS_SELECTOR,
                "u.rating.rating-md.unified-doctor-header-info__rating-text",
            ),
        )
        rating = float(rating_el.get_attribute("data-score")) if rating_el else None
        review_text = rating_el.text if rating_el else ""
        review_count = self._extraer_entero(review_text)

        foto_el = self._safe_element(
            driver,
            (
                By.XPATH,
                "/html/body/div[5]/div[3]/main/div[2]/div[1]/div[1]/section[1]/div/div/div[1]/div/div[1]/div[1]/a",
            ),
        )
        foto_url = foto_el.get_attribute("href") if foto_el else ""

        datos = {
            "fullName": nombre,
            "specialty": especialidad,
            "city": ciudad,
            "address": "",
            "phoneCountryCode": "+51",
            "phoneNumber": telefono,
            "rating": rating,
            "reviewCount": review_count,
            "sourceProfileUrl": foto_url,
        }
        return datos, tratamientos

    def _extraer_tratamientos(self, driver):
        tratamientos = []
        contenedor = self._safe_element(
            driver, (By.XPATH, self.PRICING_CONTAINER_XPATH), timeout=5
        )
        if not contenedor:
            return tratamientos

        self._click_js(driver, (By.XPATH, self.BTN_VER_PRECIOS_XPATH), timeout=3)

        lista = self._safe_element(
            driver, (By.XPATH, self.PRICING_LIST_XPATH), timeout=5
        )
        if not lista:
            return tratamientos

        items = lista.find_elements(By.XPATH, "./li")
        for item in items:
            try:
                nombre = item.find_element(By.TAG_NAME, "h3").text.strip()
            except Exception:
                continue

            precio_texto = ""
            try:
                precio_texto = (
                    item.find_element(By.CSS_SELECTOR, "div.mr-1")
                    .text.replace("\xa0", " ")
                    .strip()
                )
            except Exception:
                pass

            precio_str, currency = self._formatear_precio(precio_texto)
            tratamientos.append(
                {
                    "name": nombre,
                    "price": precio_str,
                    "currency": currency,
                    "durationMinutes": self.DEFAULT_TREATMENT_DURATION,
                }
            )

        return tratamientos

    def _formatear_precio(self, texto):
        if not texto:
            return "", ""
        tokens = re.findall(r"\d+(?:[.,]\d+)*", texto)
        valores = []
        for token in tokens:
            normalizado = self._normalizar_numero_precio(token)
            if normalizado:
                valores.append(normalizado)
            if len(valores) == 2:
                break
        if not valores:
            return "", ""
        if len(valores) == 1:
            return valores[0], "PEN"
        return f"{valores[0]} - {valores[1]}", "PEN"

    def _normalizar_numero_precio(self, token):
        token = token.strip()
        if not token:
            return None

        ultima_coma = token.rfind(",")
        ultimo_punto = token.rfind(".")
        ultimo_sep = max(ultima_coma, ultimo_punto)

        if ultimo_sep == -1:
            solo_digitos = re.sub(r"\D", "", token)
            if not solo_digitos:
                return None
            return f"{int(solo_digitos):.2f}"

        digitos_despues = len(token) - ultimo_sep - 1
        sep_char = token[ultimo_sep]

        if digitos_despues in (1, 2):
            entero = token[:ultimo_sep]
            decimal = token[ultimo_sep + 1 :]
            if sep_char == ",":
                entero = entero.replace(".", "").replace(",", "")
                numero = f"{entero}.{decimal}"
            else:
                entero = entero.replace(",", "")
                numero = f"{entero}.{decimal}"
            try:
                return f"{float(numero):.2f}"
            except ValueError:
                return None
        else:
            solo_digitos = re.sub(r"\D", "", token)
            if not solo_digitos:
                return None
            return f"{int(solo_digitos):.2f}"

    def _extraer_disponibilidad(self, driver):
        contenedor_inicial = self._obtener_contenedor_calendario(driver)
        if not contenedor_inicial:
            return []

        fechas_iniciales = self._obtener_fechas_visibles(contenedor_inicial)
        if not fechas_iniciales:
            return []

        hoy = self._buscar_dia_actual(contenedor_inicial) or min(fechas_iniciales)
        limite = hoy + timedelta(days=self.WEEK_LOOKAHEAD_DAYS)
        dias_objetivo = (limite - hoy).days + 1

        slots = []
        fechas_cubiertas = set()
        avances = 0

        while True:
            contenedor = self._obtener_contenedor_calendario(driver)
            if not contenedor:
                break

            dias = contenedor.find_elements(By.CSS_SELECTOR, ".calendar-day")
            if not dias:
                break

            fechas_visibles = []
            for dia in dias:
                fecha = self._fecha_dia(dia, referencia=hoy)
                if not fecha:
                    continue
                fechas_visibles.append(fecha)

                if hoy <= fecha <= limite:
                    if fecha not in fechas_cubiertas:
                        fechas_cubiertas.add(fecha)
                    slots.extend(self._extraer_slots_de_dia(dia, fecha))

            if len(fechas_cubiertas) >= dias_objetivo:
                break

            ultimo_visible = max(fechas_visibles) if fechas_visibles else hoy
            if ultimo_visible >= limite or avances >= self.MAX_CALENDAR_ADVANCES:
                break
            if not self._click_js(driver, (By.XPATH, self.BTN_SIGUIENTE_SEMANA_XPATH)):
                break

            avances += 1
            time.sleep(1)

        return [
            slot
            for slot in slots
            if hoy <= datetime.fromisoformat(slot["startAt"]).date() <= limite
        ]

    def _obtener_fechas_visibles(self, contenedor, referencia=None):
        fechas = []
        for dia in contenedor.find_elements(By.CSS_SELECTOR, ".calendar-day"):
            fecha = self._fecha_dia(dia, referencia)
            if fecha:
                fechas.append(fecha)
        return fechas

    def _buscar_dia_actual(self, contenedor):
        for dia in contenedor.find_elements(By.CSS_SELECTOR, ".calendar-day"):
            texto = self._texto_fecha_dia(dia).lower()
            if "hoy" in texto:
                fecha = self._fecha_dia(dia, referencia=datetime.now().date())
                if fecha:
                    return fecha
        return None

    def _fecha_dia(self, dia, referencia=None):
        for attr in ("data-date", "data-day", "data-date-iso", "data-day-full"):
            try:
                valor = dia.get_attribute(attr)
            except StaleElementReferenceException:
                return None
            fecha = self._parse_iso_date(valor)
            if fecha:
                return fecha
        texto = self._texto_fecha_dia(dia)
        if not texto:
            return None
        ref = referencia or datetime.now().date()
        return self._parsear_fecha_calendario(texto, referencia=ref)

    def _parse_iso_date(self, valor):
        if not valor:
            return None
        valor = valor.strip()
        match = re.search(r"\d{4}-\d{2}-\d{2}", valor)
        if match:
            valor = match.group(0)
        try:
            return datetime.fromisoformat(valor).date()
        except ValueError:
            return None

    def _extraer_slots_de_dia(self, dia, fecha):
        slots = []
        botones = dia.find_elements(By.CSS_SELECTOR, "button.calendar-slot")
        for boton in botones:
            try:
                clases = (boton.get_attribute("class") or "").lower()
                titulo = (boton.get_attribute("title") or "").lower()
            except StaleElementReferenceException:
                continue
            if (
                "calendar-slot-booked" in clases
                or "calendar-slot-placeholder" in clases
                or "placeholder" in clases
                or "agendada" in titulo
                or "ocupada" in titulo
            ):
                continue
            try:
                hora = boton.text.strip()
            except StaleElementReferenceException:
                continue

            if not hora or hora == "-":
                continue
            try:
                hora_dt = datetime.strptime(hora, "%H:%M").time()
            except ValueError:
                continue
            inicio = datetime.combine(fecha, hora_dt)
            fin = inicio + timedelta(minutes=self.SLOT_DURATION_MINUTES)
            slots.append(
                {
                    "startAt": inicio.isoformat(),
                    "endAt": fin.isoformat(),
                    "modality": "in_person",
                }
            )
        return slots

    def _texto_fecha_dia(self, dia):
        try:
            textos = [
                p.text.strip()
                for p in dia.find_elements(By.CSS_SELECTOR, ".calendar-day-date p")
                if p.text.strip()
            ]
            if textos:
                return " ".join(textos)
        except Exception:
            pass
        return ""

    def _parsear_fecha_calendario(self, texto, referencia=None):
        if not texto:
            return None

        referencia = referencia or datetime.now().date()
        texto_norm = (
            unicodedata.normalize("NFKD", texto)
            .encode("ascii", "ignore")
            .decode("ascii")
            .lower()
        )

        if "hoy" in texto_norm:
            return referencia
        if "manana" in texto_norm:
            return referencia + timedelta(days=1)

        match_dia = re.search(r"\b(\d{1,2})\b", texto_norm)
        dia = int(match_dia.group(1)) if match_dia else None

        mes = None
        for token in re.findall(r"[a-z]+", texto_norm):
            mes = self._mes_desde_token(token)
            if mes:
                break

        if dia is None or mes is None:
            return None

        year = referencia.year
        diff = mes - referencia.month
        if diff < -6:
            year += 1
        elif diff > 6:
            year -= 1

        return datetime(year, mes, dia).date()

    def _mes_desde_token(self, token):
        if not token:
            return None
        token = token.lower()
        if token in self.MONTH_MAP:
            return self.MONTH_MAP[token]
        abreviado = token[:3]
        return self.MONTH_MAP.get(abreviado)

    def _address_context(self, driver):
        try:
            tab_activa = WebDriverWait(driver, 5).until(
                EC.presence_of_element_located(
                    (By.CSS_SELECTOR, "ul.nav-tabs .nav-link.active[data-address-id]")
                )
            )
            address_id = tab_activa.get_attribute("data-address-id")
            if not address_id:
                return None, None
            bloque = driver.find_element(
                By.CSS_SELECTOR, f"section[data-address-id='{address_id}']"
            )
            return address_id, bloque
        except TimeoutException:
            logging.warning("No se encontró bloque de dirección activo")
            return None, None

    def _extraer_telefono(self, driver):
        try:
            address_id, bloque = self._address_context(driver)
            if not address_id or not bloque:
                return ""
            try:
                boton = bloque.find_element(
                    By.XPATH,
                    ".//u[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ', 'abcdefghijklmnopqrstuvwxyzáéíóúü'),'mostrar número de teléfono')]/ancestor::button",
                )
            except NoSuchElementException:
                logging.info("Perfil sin botón de teléfono visible")
                return ""
            driver.execute_script(
                "arguments[0].scrollIntoView({block: 'center'});", boton
            )
            driver.execute_script("arguments[0].click();", boton)

            telefono_xpath = f"//section[@data-address-id='{address_id}']{self.POPUP_PHONE_REL_XPATH}"
            telefono = self._safe_text(
                driver,
                (By.XPATH, telefono_xpath),
                timeout=8,
            )
            driver.back()
            logging.info("Teléfono extraído (%s): %s", address_id, telefono)
            return telefono
        except TimeoutException:
            return ""

    def guardar_en_json(self, datos, destino="doctoralia.json"):
        with open(destino, "w", encoding="utf-8") as archivo:
            json.dump(datos, archivo, ensure_ascii=False, indent=2)

    def guardar_disponibilidad(self, datos, destino="doctoralia_availability.json"):
        with open(destino, "w", encoding="utf-8") as archivo:
            json.dump(datos, archivo, ensure_ascii=False, indent=2)

    def guardar_tratamientos(self, datos, destino="doctoralia_treatments.json"):
        with open(destino, "w", encoding="utf-8") as archivo:
            json.dump(datos, archivo, ensure_ascii=False, indent=2)

    def _wait_clickable(self, driver, locator, timeout=10):
        return WebDriverWait(driver, timeout).until(EC.element_to_be_clickable(locator))

    def _safe_text(self, driver, locator, timeout=10):
        elemento = self._safe_element(driver, locator, timeout)
        time.sleep(1)
        return elemento.text.strip() if elemento else ""

    def _safe_element(self, driver, locator, timeout=10):
        try:
            return WebDriverWait(driver, timeout).until(
                EC.presence_of_element_located(locator)
            )
        except TimeoutException:
            logging.warning("No se encontró elemento: %s", locator)
            return None

    def _click_js(self, driver, locator, timeout=5):
        try:
            elemento = self._wait_clickable(driver, locator, timeout)
            driver.execute_script(
                "arguments[0].scrollIntoView({block: 'center'});", elemento
            )
            driver.execute_script("arguments[0].click();", elemento)
            return True
        except TimeoutException:
            logging.warning("No se pudo hacer clic en el elemento: %s", locator)
            return False

    def _safe_enlace_tarjeta(self, tarjeta):
        try:
            span = tarjeta.find_element(
                By.CSS_SELECTOR, '[data-tracking-id="result-card-name"]'
            )
            return span.find_element(By.XPATH, "./ancestor::a[1]")
        except Exception:
            try:
                return tarjeta.find_element(By.TAG_NAME, "a")
            except Exception:

                return None

    def _extraer_entero(self, texto):
        match = re.search(r"\d+", texto.replace(".", ""))
        return int(match.group()) if match else 0

    def _recopilar_urls(self, driver, max_items):
        registros = []
        intentos_scroll = 0

        while len(registros) < max_items and intentos_scroll < 8:
            lista = self._esperar_lista(driver)
            tarjetas = lista.find_elements(By.TAG_NAME, "li")

            for tarjeta in tarjetas:
                if len(registros) >= max_items:
                    break
                try:
                    enlace = self._safe_enlace_tarjeta(tarjeta)
                except StaleElementReferenceException:
                    continue
                if not enlace:
                    continue

                href = enlace.get_attribute("href")
                if href and href not in {reg["url"] for reg in registros}:
                    address = self._extraer_direccion_card(tarjeta)
                    registros.append({"url": href, "address": address})

            if len(registros) < max_items and tarjetas:
                driver.execute_script(
                    "arguments[0].scrollIntoView({block: 'end'});", tarjetas[-1]
                )
                time.sleep(1)

            intentos_scroll += 1

        return registros

    def _extraer_direccion_card(self, tarjeta):
        try:
            return tarjeta.find_element(
                By.XPATH, self.CARD_ADDRESS_REL_XPATH
            ).text.strip()
        except Exception:
            return ""


if __name__ == "__main__":
    scraper = DoctoraLiascraping()
    logging.info("Iniciando scraping")
    consultas = [
        {"especialidad": "Ginecólogo", "provincias": "Lima", "max_items": 10},
        {"especialidad": "Pediatra", "provincias": "Lima", "max_items": 10},
        {"especialidad": "Dermatólogo", "provincias": "Lima", "max_items": 10},
        {"especialidad": "Ginecólogo", "provincias": "Arequipa", "max_items": 10},
        {"especialidad": "Pediatra", "provincias": "Arequipa", "max_items": 10},
        {"especialidad": "Dermatólogo", "provincias": "Arequipa", "max_items": 10},
        {"especialidad": "Ginecólogo", "provincias": "Trujillo", "max_items": 10},
        {"especialidad": "Pediatra", "provincias": "Trujillo", "max_items": 10},
        {"especialidad": "Dermatólogo", "provincias": "Trujillo", "max_items": 10},
    ]
    scraper.ejecutar_consultas(consultas)
    logging.info("Proceso completado")
