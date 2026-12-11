"""Drop a declared-but-missing MTP (nextn) layer from a Qwen3.5 GGUF.

Some merge/convert pipelines write `<arch>.nextn_predict_layers = 1` and count the MTP block in
`block_count` (and in per-layer arrays such as `attention.recurrent_layers`) but leave out its
tensors. llama.cpp then aborts with "MTP block missing nextn.eh_proj". This rewrites the header
to the layers whose tensors really exist; tensor data is copied byte for byte.

    python tools/fix_gguf_mtp.py IN.gguf OUT.gguf
"""
import sys

import gguf


def main(src: str, dst: str) -> None:
    reader = gguf.GGUFReader(src)
    arch = reader.fields["general.architecture"].contents()
    layers = 1 + max(int(t.name.split(".")[1]) for t in reader.tensors if t.name.startswith("blk."))
    declared = reader.fields[f"{arch}.block_count"].contents()
    if declared == layers:
        sys.exit(f"nothing to fix: block_count {declared} matches the tensors")
    print(f"{arch}: block_count {declared} -> {layers}, nextn_predict_layers -> 0")

    writer = gguf.GGUFWriter(dst, arch=arch, endianess=reader.endianess)
    align = reader.fields.get("general.alignment")
    if align is not None:
        writer.data_alignment = align.contents()
    for field in reader.fields.values():
        if field.name == "general.architecture" or field.name.startswith("GGUF."):
            continue
        vtype = field.types[0]
        sub = field.types[-1] if vtype == gguf.GGUFValueType.ARRAY else None
        val = field.contents()
        if field.name == f"{arch}.block_count":
            val = layers
        elif field.name == f"{arch}.nextn_predict_layers":
            val = 0
        elif vtype == gguf.GGUFValueType.ARRAY and len(val) == declared and sub != gguf.GGUFValueType.STRING:
            print(f"  {field.name}: {len(val)} -> {layers} entries")
            val = val[:layers]
        writer.add_key_value(field.name, val, vtype, sub_type=sub)
    for t in reader.tensors:
        writer.add_tensor_info(t.name, t.data.shape, t.data.dtype, t.data.nbytes, t.tensor_type)
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_ti_data_to_file()
    for t in reader.tensors:
        writer.write_tensor_data(t.data, tensor_endianess=reader.endianess)
    writer.close()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
