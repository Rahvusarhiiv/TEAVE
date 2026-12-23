"""Build browser-ready FP32 exports from TEAVE's pinned upstream weights.

Exporting the original PyTorch checkpoints requires TEAVE[ner] and onnx.
Staging the existing Russian ONNX export only requires huggingface-hub.
Run `python -m teave.browser_export OUTPUT [--language fi] [--cache-dir PATH]`.
This command writes local files only. It never uploads model weights.
"""

import argparse
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from ._models import MODELS, RAPIDO_ONNX, prepare_model
from .browser import model_spec


CHUNK_BYTES=1_400_000_000  # Keep each data file below browser ArrayBuffer limits.

def package_graph(source,target):
    import onnx
    from onnx.external_data_helper import ExternalDataInfo, set_external_data
    target.mkdir(parents=True,exist_ok=True)
    if (target/'model.onnx').exists():
        raise ValueError(f'Output already exists: {target}; use a new output directory rather than overwriting it')
    model=onnx.load(source,load_external_data=False)
    chunk=0;offset=0;handle=None
    try:
        for tensor in model.graph.initializer:
            external=tensor.data_location==onnx.TensorProto.EXTERNAL
            if not external and not tensor.HasField('raw_data'):continue
            info=ExternalDataInfo(tensor) if external else None
            if info:
                original=(source.parent/info.location).resolve()
                if source.parent.resolve() not in original.parents:raise ValueError('Unsafe external tensor path')
                length=info.length if info.length is not None else original.stat().st_size-(info.offset or 0)
            else:length=len(tensor.raw_data)
            if length>CHUNK_BYTES:raise ValueError('An individual tensor is too large for the browser packaging budget')
            if handle is None or offset+length>CHUNK_BYTES:
                if handle:handle.close();chunk+=1
                filename='model.onnx_data'+(f'_{chunk}' if chunk else '')
                handle=(target/filename).open('xb');offset=0
            if info:
                with original.open('rb') as stream:
                    stream.seek(info.offset or 0);remaining=length
                    while remaining:
                        data=stream.read(min(8*1024*1024,remaining))
                        if not data:raise ValueError('Truncated external tensor')
                        handle.write(data);remaining-=len(data)
            else:handle.write(tensor.raw_data)
            # set_external_data requires a raw_data field; a dummy field is
            # immediately cleared. Existing external bytes are copied verbatim.
            if not tensor.HasField('raw_data'):tensor.raw_data=b''
            set_external_data(tensor,location=filename,offset=offset,length=length)
            tensor.ClearField('raw_data');offset+=length
        onnx.save_model(model,target/'model.onnx')
    finally:
        if handle:handle.close()
    onnx.checker.check_model(str(target/'model.onnx'))
    return chunk+1 if handle else 0

def fetch_rapido_bundle(target: Path, cache_dir: Path | None, *, local_only=False):
    """Stage Rapido's verified data-only export, never run upstream model code."""
    from huggingface_hub import hf_hub_download

    model = RAPIDO_ONNX
    snapshot = prepare_model(model, cache_dir, local_files_only=local_only)
    required = (model.config, model.tokenizer, model.weights, *model.extra_artifacts)
    with TemporaryDirectory(prefix=".teave-export-", dir=target.parent) as temp:
        stage = Path(temp) / "assets"
        (stage / "onnx").mkdir(parents=True)
        for artifact in required:
            destination = Path(artifact.filename)
            if destination.suffix == ".json":
                destination = Path(destination.name)
            copyfile(snapshot / artifact.filename, stage / destination)
        for filename in ('tokenizer_config.json', 'provenance.json', 'LICENSE', 'README.md'):
            remote = filename if filename == "tokenizer_config.json" else "onnx/" + filename
            path = hf_hub_download(model.repo, remote, revision=model.revision, cache_dir=cache_dir,
                                   local_files_only=local_only, token=False, endpoint="https://huggingface.co")
            copyfile(path, stage / filename)
        spec = model_spec("ru")
        provenance = json.loads((stage / "provenance.json").read_text(encoding="utf-8"))
        if provenance != {"source_model": spec["source"], "source_revision": spec["revision"],
                          "dtype": "fp32", "decoder": "crf"}:
            raise ValueError("The Rapido ONNX export or decoder did not match the pinned model")
        stage.rename(target)


def export(language, output: Path, cache_dir: Path | None, *, local_only=False):
    spec = model_spec(language)
    folder = output / str(spec["id"])
    if folder.exists():
        raise FileExistsError(f"Refusing to overwrite {folder}; use a fresh output directory")
    output.mkdir(parents=True, exist_ok=True)
    if language == "ru":
        fetch_rapido_bundle(folder, cache_dir, local_only=local_only)
        return
    import torch
    from transformers import AutoModelForTokenClassification, AutoTokenizer

    source = prepare_model(MODELS[language], cache_dir, local_files_only=local_only)
    torch.set_num_threads(2)
    tokenizer = AutoTokenizer.from_pretrained(source, local_files_only=True, trust_remote_code=False)
    model = AutoModelForTokenClassification.from_pretrained(
        source, local_files_only=True, trust_remote_code=False, dtype=torch.float32, attn_implementation="eager",
    ).eval()

    class Logits(torch.nn.Module):
        def forward(self, input_ids, attention_mask, token_type_ids=None):
            # Transformers creates a data-dependent mask that cannot be traced.
            # Prebuild the same additive mask in FP32.
            mask = (1.0-attention_mask[:, None, None, :].float()) * torch.finfo(torch.float32).min
            kwargs = {"token_type_ids": token_type_ids} if token_type_ids is not None else {}
            return self.model(input_ids=input_ids, attention_mask=mask, **kwargs).logits

    wrapper = Logits()
    wrapper.model = model
    batch = tokenizer("Name and location", return_tensors="pt")
    names = ["input_ids", "attention_mask"]
    if spec["tokenizer"] == "wordpiece":
        names.append("token_type_ids")
    # Stage beside the target, so a failed multi-GB conversion leaves no partial
    # published model folder and never removes user-managed files.
    with TemporaryDirectory(prefix=".teave-export-", dir=output) as temp:
        stage = Path(temp)
        raw = stage / "model.onnx"
        torch.onnx.export(wrapper.eval(), tuple(batch[name] for name in names), str(raw),
                          input_names=names, output_names=["logits"], opset_version=17,
                          dynamic_axes={name: {0: "batch", 1: "sequence"} for name in (*names, "logits")},
                          dynamo=False, external_data=True)
        target = stage / "assets"
        chunks = package_graph(raw, target / "onnx")
        tokenizer.save_pretrained(target)
        config = model.config.to_dict()
        config["transformers.js_config"] = {"use_external_data_format": {"model.onnx": chunks}}
        (target / "config.json").write_text(json.dumps(config, default=str), encoding="utf-8")
        (target / "provenance.json").write_text(json.dumps({
            "source_model": spec["source"], "source_revision": spec["revision"], "dtype": "fp32",
        }, indent=2), encoding="utf-8")
        target.rename(folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--language", choices=tuple(MODELS), action="append")
    parser.add_argument("--cache-dir", type=Path)
    parser.add_argument("--local-files-only", action="store_true")
    args = parser.parse_args()
    seen = set()
    for language in args.language or MODELS:
        if model_spec(language)["id"] not in seen:
            export(language, args.output, args.cache_dir, local_only=args.local_files_only)
            seen.add(model_spec(language)["id"])


if __name__ == "__main__":
    main()
