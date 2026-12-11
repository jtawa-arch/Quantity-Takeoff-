"""Bancada offline: criar gabarito revisado e avaliar uma exportação JSON."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bauen.evaluation import evaluate, make_ground_truth


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    gold=commands.add_parser('gabarito',help='Congelar levantamento independente revisado')
    gold.add_argument('exportacao',type=Path)
    gold.add_argument('--escopo',action='append',required=True,metavar='ARQUIVO_ID:PAGINA:EQUIPAMENTO',
                      help='Pode repetir; número de página começa em 1 na linha de comando.')
    gold.add_argument('--revisor',required=True)
    gold.add_argument('--confirmar-completo',action='store_true')
    gold.add_argument('--permitir-automaticos-revisados',action='store_true',
                      help='Somente se cada ocorrência automática foi conferida individualmente.')
    score=commands.add_parser('avaliar',help='Precisão, recall, F1, falsos positivos e omissões')
    score.add_argument('gabarito',type=Path);score.add_argument('previsoes',type=Path)
    score.add_argument('--tolerancia-pt',type=float,default=6)
    score.add_argument('--origens',default='pdf-auto',help='Lista por vírgula; padrão: pdf-auto')
    for command in (gold,score):
        command.add_argument('--saida',type=Path,required=True)
    args=parser.parse_args()
    def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
    try:
        if args.command=='gabarito':
            scopes=[]
            for spec in args.escopo:
                file,page,category=spec.split(':',2);scopes.append((file,int(page)-1,category))
            result=make_ground_truth(read(args.exportacao),scopes,args.revisor,
                       complete=args.confirmar_completo,allow_reviewed_auto=args.permitir_automaticos_revisados)
        else:
            result=evaluate(read(args.gabarito),read(args.previsoes),args.tolerancia_pt,
                            tuple(args.origens.split(',')))
        # Avoid replacing a previously frozen benchmark or the input export.
        with args.saida.open('x',encoding='utf-8') as output:
            json.dump(result,output,ensure_ascii=False,indent=2,allow_nan=False)
            output.write('\n')
    except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
        parser.exit(2,'Não foi possível avaliar: '+str(exc)+'\n')
    print('Arquivo criado: '+str(args.saida))
    if args.command=='avaliar':
        metrics=result['candidate_metrics']
        print(f"Acertos: {metrics['tp']} | Falsos positivos: {metrics['fp']} | Omissões: {metrics['fn']}")
        for key in ('precision','recall','f1'):
            print(key+': '+('não definido' if metrics[key] is None else f'{metrics[key]:.2%}'))


if __name__=='__main__':main()
