# EC-18 üçüncü taraf bağımlılık ve lisans kayıtları

Kaynak arşivi Git’te izlenen proje kodu, yapılandırmalar ve belgelerden oluşur. EDA dağıtımları, upstream checkout, Python wheel’leri, Node paketleri, Chromium, CUDA, GGUF ve tarihsel deney kopyaları haricî bağımlılıklardır. Aşağıdaki lisanslar ilgili dış bileşene aittir. Proje kaynakları için arşiv oluşturulması yeni bir lisans izni oluşturmaz.

| Bağımlılık | Kaynak ve lisans kaydı |
|---|---|
| OSS CAD Suite ve Yosys, Slang, EQY, SBY, Bitwuzla, Verilator, Icarus | Sabit 2026-10-25 paketindeki bileşenlerin kendi lisansları korunur. Tek bir lisans bütün pakete uygulanmaz. Kurulu paket `.tools/oss-cad-suite/license/` içerir. [Kilit](../configs/eda_toolchain.lock.json) · [Resmî dağıtım](https://github.com/YosysHQ/oss-cad-suite-build) |
| Nangate45 / OpenSTA / OpenROAD | Liberty/LEF ve lisans dosyası sabit ORFS kaynaklarından alınır. OpenSTA ve OpenROAD kendi upstream lisanslarıyla edinilir. OpenROAD, temel release için isteğe bağlıdır. [Yerel kurulum ve pinler](TECHNOLOGY_TOOLCHAIN.md) · [OpenROAD](https://github.com/The-OpenROAD-Project/OpenROAD) |
| CV32E40P / sv2v | CV32E40P lisansı ve dosya başlıkları upstream checkout ile korunur. sv2v pin ve sürüm bilgisi ayrı kilittedir. [Upstream lisans kapsamı](../third_party/README.md) · [sv2v kilidi](../configs/sv2v_source.lock.json) |
| llama.cpp | MIT. CPU ve CUDA ikilileri aynı b12753 sürümüne bağlıdır. [Sürüm ve vendor dosyaları](https://github.com/ggml-org/llama.cpp/releases/tag/b12753) |
| NVIDIA CUDA runtime | Kullanılan CUDA 12.8 çalışma zamanı kütüphanelerinin lisans ve dağıtım şartları NVIDIA tarafından belirlenir. [CUDA 12.8 EULA](https://docs.nvidia.com/cuda/archive/12.8.0/eula/index.html) |
| Qwen2.5-Coder GGUF 0.5B ve 1.5B | Her iki model kartı Apache-2.0 listeler. Dosya SHA değerleri model kilitlerinde. [0.5B](https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF) · [1.5B](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF) |
| Python, Node.js, Playwright, Chromium | Backend Python standart kütüphanesini kullanır. Geliştirici kilidindeki wheel’ler ve Playwright/Chromium kurulumları kendi LICENSE/NOTICE kayıtlarıyla ayrı tutulur. Frontend runtime için Node paketi gerekmez. [Python test sürümleri](../requirements-dev.txt) · [Playwright](https://github.com/microsoft/playwright) |

Paketin tam kaynak, lock ve release kaydı iç manifestte, arşivin SHA’sı dış `SHA256SUMS` dosyasında bulunur. Dış bağımlılıklar edinilirken kaynak, lisans ve checksum birlikte doğrulanır.
