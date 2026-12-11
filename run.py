import argparse
import threading
import webbrowser
import socket
from bauen.app import create_app
from bauen import __version__
from waitress import serve

def main():
    parser=argparse.ArgumentParser(description='BAUEN Quantitativos - servidor local independente')
    parser.add_argument('--port',type=int,default=8765)
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--data-dir')
    args=parser.parse_args()
    if not 1024<=args.port<=65535:parser.error('Porta deve estar entre 1024 e 65535.')
    # Primeiro piloto: acesso somente pelo computador local, sem exposição na rede.
    with socket.socket() as s:
        try:s.bind(('127.0.0.1',args.port))
        except OSError:parser.error(f'Porta {args.port} ocupada. Feche a outra instância ou utilize --port 8766.')
    app=create_app(args.data_dir)
    address=f'http://127.0.0.1:{args.port}'
    print(f'\nBAUEN QUANTITATIVOS {__version__}\n{address}\nDados: {app.config["DATA_DIR"]}\nMantenha esta janela aberta. Ctrl+C encerra o sistema.\n',flush=True)
    if not args.no_browser:threading.Timer(1.2,lambda:webbrowser.open(address)).start()
    serve(app,host='127.0.0.1',port=args.port,threads=4,max_request_body_size=100*1024*1024)

if __name__=='__main__':main()
