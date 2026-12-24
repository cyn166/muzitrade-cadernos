import json

from muzilab.passagem import corrente, passar


def test_versao_nova_so_quando_muda(tmp_path, capsys):
    assert passar("pesquisa", {"regra": "a"}, pasta=tmp_path)
    assert passar("pesquisa", {"regra": "a"}, pasta=tmp_path)
    assert "igual à versão 1" in capsys.readouterr().out
    assert passar("pesquisa", {"regra": "b"}, pasta=tmp_path)
    versoes = json.loads((tmp_path / "pesquisa.passagem.json").read_text(encoding="utf-8"))
    assert [v["conteudo"]["regra"] for v in versoes] == ["a", "b"]


def test_incompleto_ou_sem_o_anterior_nao_passa(tmp_path, capsys):
    assert not passar("pesquisa", {"regra": ...}, pasta=tmp_path)
    assert not passar("operacao", {"parte": 1}, recebeu="pesquisa", pasta=tmp_path)
    assert "falta o documento 'pesquisa'" in capsys.readouterr().out
    assert not list(tmp_path.iterdir())


def test_a_corrente_acusa_quem_ficou_com_a_versao_velha(tmp_path, capsys):
    passar("pesquisa", {"media": 100}, pasta=tmp_path)
    passar("operacao", {"parte": 0.5}, recebeu="pesquisa", pasta=tmp_path)
    assert not corrente("pesquisa", "operacao", "sistema", pasta=tmp_path)
    passar("sistema", {"codigo": "x"}, recebeu="operacao", pasta=tmp_path)
    assert corrente("pesquisa", "operacao", "sistema", pasta=tmp_path)
    passar("pesquisa", {"media": 150}, pasta=tmp_path)
    capsys.readouterr()
    assert not corrente("pesquisa", "operacao", "sistema", pasta=tmp_path)
    dito = capsys.readouterr().out
    assert "operacao: VELHO. Usou a versão 1 de 'pesquisa', e já existe a 2" in dito
    assert "sistema: espere" in dito
    passar("operacao", {"parte": 0.5}, recebeu="pesquisa", pasta=tmp_path)  # o texto é o mesmo, e a versão recebida é outra
    assert not corrente("pesquisa", "operacao", "sistema", pasta=tmp_path)
    passar("sistema", {"codigo": "x"}, recebeu="operacao", pasta=tmp_path)
    assert corrente("pesquisa", "operacao", "sistema", pasta=tmp_path)
