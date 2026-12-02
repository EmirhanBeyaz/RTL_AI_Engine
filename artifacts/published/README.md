# Akademik demo kanıtları

2 Aralık 2026 tarihli backend API doğrulamasından ALU4 ve CV32E40P RV32IMFC compressed decoder kayıtları seçildi. [Deney özeti ve SHA-256 kayıtları](academic-demo.json), gerçek pozitif ve negatif EQY sonuçlarını, özgün RTL replay değerlerini ve teknoloji ölçümlerini içerir.

| Deney | EQY | Yosys ve OpenSTA | RTL → mapped netlist |
|---|---|---|---|
| ALU4 | [PASS](alu4-eqy-pass.txt) · [FAIL](alu4-eqy-fail.txt) | [Hücre istatistikleri](alu4-yosys-tech-stat.json) · [STA](alu4-opensta.log) | [SBY PASS](alu4-mapped-proof.txt) |
| CV32E40P RV32IMFC decoder | [PASS](rv32imfc-decoder-eqy-pass.txt) · [FAIL](rv32imfc-decoder-eqy-fail.txt) | [Hücre istatistikleri](rv32imfc-decoder-yosys-tech-stat.json) · [STA](rv32imfc-decoder-opensta.log) | [SBY PASS](rv32imfc-decoder-mapped-proof.txt) |

Çalışma dizininin mutlak yolu geçen loglarda yol `<workspace>` olarak gösterilir. Özet her seçilmiş dosya için orijinal ve depodaki SHA-256 değerlerini verir. Bu dosyalar kaydedilmiş koşulardan alınmıştır. Tam deney arşivi ve dondurulmuş çekirdek deneylerinin bağımlılıkları çalışma makinesindedir. [Deney kapsamı ve yeniden çalıştırma](../../docs/ACADEMIC_DEMO_BACKEND_API.md).
