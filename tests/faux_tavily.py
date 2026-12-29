"""Faux serveur Tavily, local et gratuit : il imite POST /search et GET /usage avec des réponses SIMULÉES.

    with FauxTavily([(200, {"results": [...]})]) as serveur: ...
Les réponses sont servies dans l'ordre ; la dernière est répétée. serveur.recues contient les requêtes reçues.
"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FAUSSE_CLE = "tvly-factice"      # trop courte pour ressembler à une vraie clé


def page(url, content="Contenu simulé de la page.", title="Titre simulé", score=0.8, **autres):
    """Un résultat, avec les champs documentés par Tavily."""
    return {"title": title, "url": url, "content": content, "score": score, "raw_content": None, **autres}


class FauxTavily:
    def __init__(self, reponses, en_tetes=None, attente=0):
        self.reponses, self.en_tetes, self.attente, self.recues = list(reponses), en_tetes or {}, attente, []

    def __enter__(self):
        faux = self

        class Reponse(BaseHTTPRequestHandler):
            def repondre(self):
                taille = int(self.headers.get("Content-Length", 0))
                corps = json.loads(self.rfile.read(taille) or b"{}")
                faux.recues.append({"chemin": self.path, "corps": corps, "cle": self.headers.get("Authorization")})
                code, contenu = faux.reponses[min(len(faux.recues), len(faux.reponses)) - 1]
                threading.Event().wait(faux.attente)
                octets = contenu if isinstance(contenu, bytes) else json.dumps(contenu).encode()
                try:
                    self.send_response(code)
                    for nom, valeur in {**faux.en_tetes, "Content-Length": len(octets)}.items():
                        self.send_header(nom, str(valeur))
                    self.end_headers()
                    self.wfile.write(octets)
                except OSError:
                    pass                               # le client est parti : cas du délai dépassé

            do_GET = do_POST = repondre

            def log_message(self, *args):
                pass

        self.serveur = ThreadingHTTPServer(("127.0.0.1", 0), Reponse)
        threading.Thread(target=self.serveur.serve_forever, args=(0.02,), daemon=True).start()
        self.avant = {n: os.environ.get(n) for n in ("TAVILY_API_BASE", "TAVILY_API_KEY", "NO_PROXY")}
        os.environ.update(TAVILY_API_BASE=f"http://127.0.0.1:{self.serveur.server_port}", TAVILY_API_KEY=FAUSSE_CLE,
                          NO_PROXY="127.0.0.1")
        return self

    def __exit__(self, *args):
        self.serveur.shutdown()
        self.serveur.server_close()
        for nom, valeur in self.avant.items():         # la vraie clé, si elle existe, est remise en place
            os.environ.pop(nom, None) if valeur is None else os.environ.__setitem__(nom, valeur)
