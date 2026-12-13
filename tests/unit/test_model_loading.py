import platform
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from main import load_model


@pytest.mark.parametrize(
    ("cuda_available", "device"),
    [(False, "cpu"), (True, "cuda"), (True, "cpu")],
    ids=["cpu", "cuda", "cuda-available-with-cpu-placement"],
)
def test_load_model_passes_transformers_options(monkeypatch, capsys, cuda_available, device):
    model = SimpleNamespace(device=SimpleNamespace(type=device))
    load_pretrained = Mock(return_value=model)
    load_tokenizer = Mock()
    torch = SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: cuda_available))
    transformers = SimpleNamespace(
        AutoModelForCausalLM=SimpleNamespace(from_pretrained=load_pretrained),
        AutoTokenizer=SimpleNamespace(from_pretrained=load_tokenizer),
    )
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "transformers", transformers)

    assert load_model("example/model") == (model, load_tokenizer.return_value, "transformers")
    assert f"Transformers ({device.upper()})" in capsys.readouterr().out

    if cuda_available:
        load_pretrained.assert_called_once_with(
            "example/model", device_map="auto", torch_dtype="auto", attn_implementation="eager"
        )
    else:
        load_pretrained.assert_called_once_with("example/model")


def test_load_model_uses_real_transformers_for_local_cpu_checkpoint(monkeypatch, tmp_path):
    torch = pytest.importorskip("torch")
    transformers = pytest.importorskip("transformers")
    config = transformers.GPT2Config(vocab_size=16, n_layer=1, n_head=1, n_embd=8)
    transformers.GPT2LMHeadModel(config).save_pretrained(tmp_path)
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    monkeypatch.setattr(transformers.AutoTokenizer, "from_pretrained", Mock())
    load_pretrained = Mock(wraps=transformers.AutoModelForCausalLM.from_pretrained)
    monkeypatch.setattr(transformers.AutoModelForCausalLM, "from_pretrained", load_pretrained)

    model, _, backend = load_model(str(tmp_path))

    load_pretrained.assert_called_once_with(str(tmp_path))
    assert (model.device.type, model.config.vocab_size, backend) == ("cpu", 16, "transformers")
