# Model artifacts

Keep trained weights, checkpoints, and exports in approved external artifact storage. Use an ignored directory such as `models/artifacts/` for verified local copies. Git can track the artifact manifest and reproducibility metadata. Keep credentials, signed download URLs, and actual model files out of Git.

## Validated artifact checklist

| Area | Record |
| --- | --- |
| Identity and reconstruction | Artifact version, weights reference, model architecture identifier, reconstruction configuration, and framework version |
| Input contract | Input dimensions, RGB or BGR channel convention, and normalization parameters |
| Output contract | Class-to-index mapping and classification threshold |
| Provenance | Training experiment ID, training commit and configuration, dataset sources and versions, split version, and model provenance including any upstream weights and licenses |
| Evaluation and integrity | Evaluation metrics reference, referenced split, and SHA-256 checksum |

Select the final serialization format during model design. Prefer a weights-only tensor format or another format that avoids executable Python objects. Keep the reviewed architecture and reconstruction configuration separately. Before loading, verify the source and checksum and use the framework's restricted weights-only path where applicable. Never use unsafe deserialization for untrusted artifacts.

The project has yet to produce a trained artifact or scientific evaluation metrics.
