# Deney kayıtları

| Dizin | İçerik |
|---|---|
| `experiments/` | SQLite geçmişi ve her gerçek RTL deneyinin girdileri/logları/netlistleri |
| `validation/` | Toplu test kayıtları; `latest.json` son tamamlanan kabul edilmiş kontrolü gösterir; PASS_WITH_WARNINGS tanılar içerir |
| `platforms/cv32e40p/` | Kaynak/sürüm doğrulaması, lint tanıları, çekirdek hiyerarşi/sentez ve blok deneyine bağlantı; latest son pilot girişimini gösterir |
| `platforms/cv32e40p_sequential/` | Sabit upstream kaynaklarını önce/sonra doğrulayan asenkron OBI blok pilotu; gerçek proof/replay deneyine bağlantı |
| `platforms/cv32e40p_clock_gate/` | CG-A source-lock/generic model bağı ve ölçümsüz gerçek proof/replay deneyine bağlantı; development ilk prototip, COMBDLY reddi ve kontrol loglarını korur; teknoloji gated-clock PPA'sı değil |
| `platforms/cv32e40p_sleep/` | CG-B source-lock ve taze CG-A bağı; doğrudan sleep/gate proof/replay deneyine bağlantı; development Slang/RTLIL incelemesi, ilk kayıt/test hataları ve logları korur; core/ICG/STA değil |
| `platforms/cv32e40p_integration/` | CG-C PARTIAL: üç core snapshot'ının gerçek saat/reset envanteri, core-elaborated decoder PASS/negatif FAIL/özgün RTL replay, native girdiler ve SQLite bağı; tam core proof/PPA değil |
| `platforms/cv32e40p_core_event/` | Deneysel bütün-top SBY/Bitwuzla modeli, wrapper/state assertion bağları, özgün kaynak sv2v→Icarus dönüşüm/replay; native TIMEOUT ile gerçek fiziksel negatif FAIL ayrıdır; core/ISA/PPA kabulü değil |
| `platforms/cv32e40p_decoder/` | Üç parametre ayarında çözücü blok proof/alan/STA, tek dosya değişimli çekirdek lint/elaborasyon/generic sentez ve bağlantı kanıtları; tam çekirdek proof/PPA değil |
| `environment/` | Araç kurulumu, kaynak paket karmaları ve ilk ortam keşfi |
| `ppa/` | Nangate45 alan/STA toplu raporları ve önce/sonra kaynak doğrulaması; gerçek deneyler mevcut `experiments/` deposunda; `development/` ilk başarısız/başarılı prototip ve regresyon kanıtları |
| `postmap/development/` | İlk Liberty import hatası, SAT/EQY/ABC/SMT fizibilite denemeleri ve korunmuş hedefli/tam kontrol logları. Güncel native proof/model/VCD/replay girdileri her deneyin `technology/postmap/` dizinindedir |
| `archive/` | Düzenleme öncesi proje ve kanıtların sıkıştırılmış tarihsel kopyası |

[Güncel doğrulama özeti](../docs/validation_results.md), [son toplu kontrol](validation/latest.json).

`archive/project_before_reorganization_2026-10-26.tar.gz`, 1.883 kaynak/belge/kanıt dosyasının düzenleme öncesi halini içerir. Arşiv oluşturulduktan sonra dosya içerikleri tek tek karşılaştırılmıştır. [Arşiv karması ve kapsam](archive/archive_manifest.json), [taşıma ve kaldırma kaydı](archive/reorganization_manifest.json).

Arşiv kurulu EDA araçlarını, sanal ortamı veya yeniden indirilebilir araç arşivini içermez. Mevcut kurulu araçlar `.tools/`, Python ortamı `.venv/` altında kalır. Eski komut kayıtlarındaki çalışma yolları tarihsel bilgidir; güncel deney yolları SQLite listeleme ve `show` komutuyla bulunur.

Ek core deneyi bayrakla istendiğinde `validation/latest_attempt.json` bütün deneyin TIMEOUT/UNKNOWN sonucunu da gösterir; `validation/latest.json` ve baseline_summary.json yalnız kabul edilmiş temel regresyon kapsamıdır. Eski dosyalar yeni proof almış gibi değiştirilmez.
