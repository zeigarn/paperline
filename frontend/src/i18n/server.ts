/**
 * The server speaks English. In Turkish, its fixed sentences are recognised here and said again. What
 * is not recognised stays as it came, and so does everything a person, a document or a model wrote.
 */
import { language } from './index'
import { tr } from './tr'

/** Names of fields and collections that the server, the examples and the log use. */
const FIELDS: Record<string, string> = {
  invoice_number: 'fatura no',
  supplier: 'tedarikçi',
  vat_id: 'vergi no',
  issue_date: 'fatura tarihi',
  due_date: 'son ödeme tarihi',
  currency: 'para birimi',
  net_amount: 'net tutar',
  vat_amount: 'KDV tutarı',
  total_amount: 'toplam tutar',
  iban: 'IBAN',
  approved_by: 'onaylayan',
  approved_at: 'onay zamanı',
  title: 'başlık',
  provider: 'hizmet sağlayıcı',
  customer: 'müşteri',
  start_date: 'başlangıç tarihi',
  end_date: 'bitiş tarihi',
  notice_period_days: 'fesih bildirim süresi (gün)',
  annual_fee: 'yıllık ücret',
  renews_automatically: 'otomatik yenilenir',
  contacts: 'ilgili kişiler',
  contact: 'ilgili kişi',
  name: 'ad',
  role: 'görev',
  email: 'e-posta',
  message: 'mesaj',
  topic: 'konu',
  category: 'kategori',
  reason: 'gerekçe',
  label: 'etiket',
  reviewed_by: 'kontrol eden',
  confirmed_by: 'doğrulayan',
  checks: 'kontroller',
  invoices: 'faturalar',
  contracts: 'sözleşmeler',
  support_requests: 'destek talepleri',
  records: 'kayıtlar',

  // What the steps produce
  filename: 'dosya adı',
  sha256: 'SHA-256',
  text: 'metin',
  pages: 'sayfa sayısı',
  characters: 'karakter sayısı',
  passed: 'kontroller başarılı',
  summary: 'özet',
  problems: 'sorunlar',
  rule: 'kural',
  case: 'durum',
  decision: 'karar',
  decided_by: 'karar veren',
  by: 'karar verenin kimliği',
  comment: 'açıklama',
  values: 'değerler',
  record_id: 'kayıt kimliği',
  collection: 'kayıt grubu',
  status_code: 'durum kodu',
  destination: 'hedef',

  // The log of a run and the activity
  attempt: 'deneme',
  worker: 'işleyici',
  nodes: 'adımlar',
  port: 'çıkış',
  code: 'kod',
  version: 'sürüm',
  hash: 'parmak izi',
  next_attempt_in_seconds: 'sonraki denemeye kalan süre (sn)',
  outcome: 'sonuç',
  description: 'tanım',
  origin: 'adres',
  display_name: 'görünen ad',
  roles: 'roller',
  confirmed_repeats: 'tekrar olduğu doğrulanan talepler',
}

/** With a capital letter. Nothing in English, or if the name is not known here. */
export function fieldName(key: string): string | undefined {
  if (language() !== 'tr' || !Object.hasOwn(FIELDS, key)) return undefined
  const name = FIELDS[key] ?? ''
  return name.charAt(0).toLocaleUpperCase('tr-TR') + name.slice(1)
}

type Sentence = readonly [english: string, turkish: string]

/** A name in braces stands for words that change. */
const SENTENCES: readonly Sentence[] = [
  // ---- Signing in, roles and requests ----
  ['The server gave an unexpected answer.', 'Sunucudan beklenmeyen bir yanıt geldi.'],
  [
    'The server cannot be reached. Check your connection.',
    'Sunucuya ulaşılamıyor. Bağlantınızı kontrol edin.',
  ],
  ['Something went wrong.', 'Bir hata oluştu.'],
  ['The email or the password is wrong.', 'E-posta ya da parola hatalı.'],
  ['The current password is wrong.', 'Mevcut parola hatalı.'],
  [
    'Too many attempts. Try again in {wait} seconds.',
    'Çok fazla deneme yapıldı. {wait} saniye sonra tekrar deneyin.',
  ],
  ['Sign in to continue.', 'Devam etmek için giriş yapın.'],
  ['Your role does not allow this.', 'Bu işlem için yetkiniz yok.'],
  ['The request is not valid.', 'İstek geçerli değil.'],
  ['The request is too large.', 'İstek çok büyük.'],
  ['This request came from another website.', 'Bu istek başka bir web sitesinden geldi.'],
  ['A value cannot be stored.', 'Bir değer kaydedilemiyor.'],
  ['An unexpected error occurred.', 'Beklenmeyen bir hata oluştu.'],
  ['This time zone does not exist.', 'Geçersiz saat dilimi.'],
  ['This workflow does not exist.', 'İş akışı bulunamadı.'],
  ['This version does not exist.', 'Sürüm bulunamadı.'],
  ['This run does not exist.', 'İşlem bulunamadı.'],
  ['This request does not exist.', 'Talep bulunamadı.'],
  ['This document does not exist.', 'Belge bulunamadı.'],
  ['This destination does not exist.', 'Hedef bulunamadı.'],
  ['This user does not exist.', 'Kullanıcı bulunamadı.'],
  [
    'There is already a user with this email.',
    'Bu e-posta adresiyle daha önce kullanıcı kaydı oluşturulmuş.',
  ],
  ['There is already a destination with this name.', 'Bu adla daha önce bir hedef oluşturulmuş.'],
  [
    'You cannot take away your own administrator access.',
    'Kendi yönetici yetkinizi kaldıramazsınız.',
  ],
  ['Use at least {number} characters.', 'En az {number} karakter kullanın.'],
  ['Use at most {number} characters.', 'En fazla {number} karakter kullanın.'],

  // ---- Workflows, runs and decisions ----
  ['This workflow is archived.', 'Bu iş akışı arşivde.'],
  ['Publish the workflow before you start it.', 'İş akışını başlatmadan önce yayımlayın.'],
  [
    'Somebody else has changed this draft. Load it again before you save.',
    'Bu taslağı başka biri değiştirdi. Kaydetmeden önce yeniden yükleyin.',
  ],
  [
    'The workflow has errors and cannot be published.',
    'İş akışında hatalar olduğu için yayımlanamıyor.',
  ],
  [
    'You have too many active runs. Wait until some have ended.',
    'Aynı anda çok sayıda işleminiz devam ediyor. Bazılarının tamamlanmasını bekleyin.',
  ],
  ['This run has already ended.', 'Bu işlem zaten sona erdi.'],
  ['This request is no longer open.', 'Bu talep artık karar beklemiyor.'],
  [
    'The decision does not belong to the values of this request. Load it again.',
    'Karar, bu talepteki değerlerle eşleşmiyor. Sayfayı yeniden yükleyin.',
  ],
  [
    'This idempotency key was already used for a different request.',
    'Bu istek anahtarı daha önce farklı bir istek için kullanılmış.',
  ],

  [
    'This version could send a webhook without the approval that it needs. Open the draft, correct what the check reports and publish it again.',
    'Bu sürüm gerekli onay olmadan webhook gönderebilir. Taslağı açın, kontrolde bildirilen sorunları giderin ve yeniden yayımlayın.',
  ],
  [
    'The same case was approved before. Load the request again and check the earlier one.',
    'Bu içerik daha önce onaylandı. Sayfayı yeniden yükleyip önceki talebi kontrol edin.',
  ],
  [
    'Say in the comment why the same case is approved again.',
    'Neden yeniden onay verdiğinizi açıklama alanına yazın.',
  ],

  // ---- The start form ----
  ['The input is not valid.', 'Girilen bilgiler geçerli değil.'],
  ['Upload a document first.', 'Önce bir belge yükleyin.'],
  ['The workflow uses no document.', 'Bu iş akışında belge kullanılmıyor.'],
  ['The workflow has no such field.', 'İş akışında böyle bir alan yok.'],
  ['This field is required.', 'Bu alan zorunludur.'],
  ['This must be text.', 'Bu alana metin girin.'],
  ['This text is longer than {number} characters.', 'Metin {number} karakterden uzun.'],
  [
    'This text contains a character that cannot be stored.',
    'Metinde kaydedilemeyen bir karakter var.',
  ],
  ['This is not a number.', 'Geçerli bir sayı değil.'],
  ['Use a date like 2026-12-31.', 'Tarihi 2026-12-31 biçiminde girin.'],
  ['This must be yes or no.', 'Evet veya Hayır seçeneğini işaretleyin.'],
  [
    'Only PDF files and UTF-8 text files are supported.',
    'Yalnızca PDF ve UTF-8 metin dosyaları desteklenir.',
  ],
  ['The file is larger than {number} KB.', 'Dosya {number} KB’den büyük.'],
  ['The file is empty.', 'Dosya boş.'],

  // ---- The check of a draft ----
  ['The ID “{id}” is used twice.', '“{id}” kimliği iki kez kullanılmış.'],
  [
    'These nodes form a loop: {names}. Loops are not supported.',
    'Şu adımlar döngü oluşturuyor: {names}. Döngüler desteklenmez.',
  ],
  [
    'A workflow can have at most {number} nodes.',
    'Bir iş akışında en fazla {number} adım olabilir.',
  ],
  [
    'A workflow can have at most {number} connections.',
    'Bir iş akışında en fazla {number} bağlantı olabilir.',
  ],
  ['There is no node type “{type}”.', '“{type}” adında bir adım türü bulunamadı.'],
  ['Choose a value.', 'Bir değer seçin.'],
  ['Choose a destination.', 'Bir hedef seçin.'],
  [
    'A name has small letters, digits and _, and starts with a letter.',
    'Ad bir harfle başlamalıdır. Yalnızca küçük harf, rakam ve alt çizgi (_) kullanabilirsiniz.',
  ],
  ['Add at least {number}.', 'En az {number} tane ekleyin.'],
  ['Something is missing here.', 'Burada eksik bir bilgi var.'],
  ['The setting “{name}” does not exist.', '“{name}” adında bir ayar yok.'],
  [
    'Set a minimum, a maximum or both.',
    'En küçük değeri, en büyük değeri ya da ikisini birden girin.',
  ],
  ['The minimum is larger than the maximum.', 'Alt sınır üst sınırı aşamaz.'],
  ['Two input fields have the same name: {names}.', 'Aynı adda iki giriş alanı var: {names}.'],
  ['Two columns have the same name: {names}.', 'Aynı adda iki sütun var: {names}.'],
  ['Two fields have the same name: {names}.', 'Aynı adda iki alan var: {names}.'],
  ['Two labels have the same name: {names}.', 'Aynı adda iki etiket var: {names}.'],
  ['Two cases have the same name: {names}.', 'Aynı adda iki durum var: {names}.'],
  ['A choice needs at least two options.', 'En az iki seçenek gereklidir.'],
  ['A list needs at least one column.', 'Liste için en az bir sütun gereklidir.'],
  ['A connection uses the missing node “{id}”.', 'Bağlantının ait olduğu “{id}” adımı bulunamadı.'],
  ['Two nodes are connected twice.', 'İki adım birbirine iki kez bağlanmış.'],
  ['“{node}” has no output “{port}”.', '“{node}” adımında “{port}” çıkışı yok.'],
  ['This destination does not exist or is not active.', 'Bu hedef mevcut değil ya da etkin değil.'],
  ['The workflow needs a start: add a trigger.', 'İş akışına bir başlangıç adımı ekleyin.'],
  ['Nothing can lead back to the start.', 'Başlangıç adımına geri bağlantı kurulamaz.'],
  [
    'Nothing leads to “{node}”, so it never runs.',
    '“{node}” adımı kendisine gelen bir bağlantı olmadığı için çalışmaz.',
  ],
  [
    '“{node}” uses the missing node “{id}”.',
    '“{node}” adımının kullandığı “{id}” adımı bulunamadı.',
  ],
  [
    '“{node}” uses “{other}”, which does not run before it.',
    '“{node}” adımının kullandığı “{other}” adımı önce çalışmalıdır.',
  ],
  ['“{node}” does not produce “{path}”.', '“{node}” adımı “{path}” değerini üretmiyor.'],
  [
    '“{node}” uses “{other}”, which can be skipped.',
    '“{node}” adımının kullandığı “{other}” adımı atlanabilir.',
  ],
  [
    'AI output from “{node}” can reach “{webhook}” without an approval. Put an approval between them.',
    '“{node}” adımının yapay zekâ çıktısı onaysız olarak “{webhook}” adımına ulaşabilir. Aralarına bir onay adımı ekleyin.',
  ],
  [
    '“{webhook}” can run after “{node}” without an approval, so a document could start it. Put an approval between them.',
    '“{node}” adımından sonra bir belge “{webhook}” adımını onay olmadan tetikleyebilir. İki adımın arasına bir onay adımı ekleyin.',
  ],
  [
    '“{node}” looks at a value that nobody has approved, and decides whether “{webhook}” runs. Use the value from the approval, or put an approval between them.',
    '“{node}” adımı, “{webhook}” adımının çalışıp çalışmayacağını onaylanmamış bir değere göre belirliyor. Onay adımındaki değeri kullanın ya da aralarına bir onay adımı ekleyin.',
  ],
  [
    '“{node}” looks at a value that can be rejected, and decides whether “{webhook}” runs. Only “Approved” may lead to “{again}”.',
    '“{node}” adımı, “{webhook}” adımının çalışıp çalışmayacağını reddedilebilecek bir değere göre belirliyor. “{again}” adımına yalnızca “Onaylandı” çıkışından geçişe izin verin.',
  ],
  [
    'The case is identified by {names}, which is not shown.',
    'Talepleri eşleştirmek için seçilen {names}, gösterilen değerler arasında yer almıyor.',
  ],
  [
    '“{webhook}” sends “{path}” directly from “{node}”. Use the value from the approval, so that the approved value is sent.',
    '“{webhook}” adımı “{path}” değerini doğrudan “{node}” adımından gönderiyor. Onaylanan değerin gönderilmesi için onay adımındaki değeri kullanın.',
  ],
  [
    '“{webhook}” sends values of “{approval}”, but it can also run without this approval. Only “Approved” may lead to it.',
    '“{webhook}” adımı “{approval}” adımının değerlerini gönderiyor, ancak bu onay olmadan da çalışabilir. Bu adıma yalnızca “Onaylandı” çıkışından ulaşılmalıdır.',
  ],
  [
    'Nothing follows after “{port}”. An unusable answer of the model fails the run.',
    '“{port}” çıkışından sonra adım yok. Modelin yanıtı kullanılamazsa işlem başarısız olur.',
  ],
  ['Nothing follows after “{port}”.', '“{port}” çıkışından sonra adım yok.'],

  // ---- Steps that failed ----
  ['The step failed unexpectedly.', 'Adım çalıştırılırken beklenmeyen bir hata oluştu.'],
  ['The result of the step is too large.', 'Adımın sonucu çok büyük.'],
  ['The worker stopped before the step was finished.', 'İşleyici, adım tamamlanmadan durdu.'],
  ['The step did not finish within {number} seconds.', 'Adım {number} saniye içinde tamamlanmadı.'],
  ['There is no text in “{path}”.', '“{path}” içinde metin yok.'],
  [
    '“{key}” has no value: its source was skipped.',
    '“{key}” için değer yok, çünkü kaynağı olan adım atlandı.',
  ],
  ['The PDF is protected with a password.', 'PDF parolayla korunuyor.'],
  ['The document has too many pages.', 'Belgenin sayfa sayısı çok fazla.'],
  ['The document contains too much text.', 'Belgedeki metin çok uzun.'],
  ['The PDF is damaged and cannot be read.', 'PDF bozuk olduğu için okunamıyor.'],
  [
    'This PDF has no text layer. Scanned pages are not supported.',
    'Bu PDF’de metin katmanı yok. Taranmış sayfalar desteklenmez.',
  ],
  ['This run has no document.', 'Bu işlemde belge yok.'],
  ['The stored file no longer exists.', 'Saklanan dosya artık mevcut değil.'],
  ['Reading the PDF took too long.', 'PDF’nin okunması çok uzun sürdü.'],
  [
    'Reading this PDF needs more memory than one document may use.',
    'Bu PDF’yi okumak için bir belgeye ayrılandan daha fazla bellek gerekiyor.',
  ],
  [
    'The PDF reader stopped unexpectedly. The file can be damaged, but it can also be a defect of the reader. The log of the worker has the kind of the error.',
    'PDF okuyucu beklenmedik şekilde durdu. Dosya bozuk olabilir ya da okuyucuda bir hata olabilir. Hatanın türü işleyicinin günlüğünde yazar.',
  ],
  [
    'This server cannot limit the memory and the time of the PDF reader, so the PDF was not opened. An administrator has to look at the log of the worker.',
    'Bu sunucu PDF okuyucunun kullanacağı belleği ve süreyi sınırlayamadığı için PDF açılmadı. Yöneticinin işleyici günlüğünü incelemesi gerekiyor.',
  ],
  ['The step does not belong to this worker any more.', 'Adım artık bu işleyiciye ait değil.'],
  [
    'The model gave no usable answer, even when asked to correct it.',
    'Model, düzeltmesi istendiği hâlde kullanılabilir bir yanıt vermedi.',
  ],
  ['The model did not answer in time.', 'Model zamanında yanıt vermedi.'],
  ['The connection to Ollama was lost.', 'Ollama bağlantısı koptu.'],
  [
    'Ollama cannot be reached at {address}. Is it running?',
    'Ollama’ya {address} adresinden ulaşılamıyor. Çalıştığından emin olun.',
  ],
  [
    'The model {model} is not installed. Run: {command}',
    '{model} modeli kurulu değil. Şu komutu çalıştırın: {command}',
  ],
  ['The model {model} is ready.', '{model} modeli hazır.'],
  ['Ollama stopped in the middle of the answer.', 'Ollama yanıtı yarıda kesti.'],
  ['Ollama reported a problem: {message}', 'Ollama bir sorun bildirdi: {message}'],
  ['Ollama refused the request: {message}', 'Ollama isteği reddetti: {message}'],
  [
    'Ollama sent something that is not an answer.',
    'Ollama’dan gelen veri geçerli bir yanıt değil.',
  ],
  [
    'The document is longer than the {number} tokens that the model may read. It was not shortened, because values could be missed.',
    'Belgedeki token sayısı modelin okuyabileceği üst sınırı ({number}) aşıyor. Bazı değerler gözden kaçabileceği için belge kısaltılmadı.',
  ],
  [
    'The answer became too long and was cut off. Ask for fewer fields, or give the model more context.',
    'Yanıt çok uzadığı için kesildi. Daha az alan isteyin ya da modelin bağlam sınırını artırın.',
  ],
  ['{number} stored answers. No model is used.', '{number} kayıtlı yanıt. Model kullanılmıyor.'],
  [
    'The mock provider only knows the sample documents. Use one of them, or set PAPERLINE_AI_PROVIDER=ollama to read other documents.',
    'Demo modunda yalnızca örnek belgeler okunabilir. Bu belgelerden birini kullanın veya diğer belgeleri okumak için PAPERLINE_AI_PROVIDER=ollama ayarını yapın.',
  ],

  // ---- Webhooks ----
  ['The time for the whole request is over.', 'İstek için ayrılan toplam süre doldu.'],
  [
    'The destination of this webhook is not active any more.',
    'Bu webhook’un hedefi artık etkin değil.',
  ],
  ['The server has no variable {name}.', 'Sunucuda {name} değişkeni tanımlı değil.'],
  ['“{key}” was not approved, so it is not sent.', '“{key}” onaylanmadığı için gönderilmedi.'],
  [
    'A document or a model could start this webhook without an approval. Nothing was sent. Open the workflow, correct it and publish it again.',
    'Bir belge ya da model bu webhook’u onaysız başlatabilirdi. Hiçbir şey gönderilmedi. İş akışını açıp düzeltin ve yeniden yayımlayın.',
  ],
  ['{name} cannot be reached.', '{name} hedefine ulaşılamıyor.'],
  ['{name} has no valid certificate.', '{name} hedefinin geçerli bir sertifikası yok.'],
  ['{name} answered with status {status}.', '{name} hedefinden {status} durum kodu geldi.'],
  [
    '{name} answered with a redirect, which is not followed.',
    '{name} hedefi yönlendirme yanıtı verdi. Yönlendirmeler izlenmez.',
  ],
  [
    '{name} gave no answer. It may have received the request. The next attempt has the same ID, so it can recognise the repetition.',
    '{name} hedefinden yanıt gelmedi. İstek hedefe ulaşmış olabilir. Sonraki denemede aynı istek kimliği kullanılacak. Böylece alıcı aynı isteğin tekrar gönderildiğini anlayabilir.',
  ],
  ['The signing key has to start with {prefix}', 'İmza anahtarı {prefix} ile başlamalıdır'],
  [
    'The signing key has to have between 24 and 64 bytes.',
    'İmza anahtarı 24 ile 64 bayt arasında olmalıdır.',
  ],
  ['The signing key is not valid Base64.', 'İmza anahtarı geçerli bir Base64 değeri değil.'],
  ['This is not a valid web address.', 'Geçerli bir web adresi değil.'],
  [
    'The address has to start with https:// and contain a host.',
    'Adres https:// ile başlamalı ve bir sunucu adı içermelidir.',
  ],
  ['The address has to start with https://.', 'Adres https:// ile başlamalıdır.'],
  [
    'The address must not contain a user name or a password.',
    'Adreste kullanıcı adı ya da parola bulunamaz.',
  ],
  ['The host in the address is not valid.', 'Adresteki sunucu adı geçerli değil.'],
  ['The port in the address is not valid.', 'Adresteki port geçerli değil.'],
  ['The address must not contain a # part.', 'Adres, # işaretiyle başlayan bir bölüm içeremez.'],
  ['Addresses in private networks are not allowed.', 'Özel ağlardaki adreslere izin verilmez.'],
  ['No address was found for {host}.', '{host} için adres bulunamadı.'],
  [
    '{host} leads to a private network, which is not allowed.',
    '{host} özel bir ağa yönleniyor. Buna izin verilmez.',
  ],

  // ---- The decision as the server saves it ----
  ['approved', 'onaylandı'],
  ['rejected', 'reddedildi'],

  // ---- The most common error of a step, from its code ----
  ['address refused', 'adres reddedildi'],
  ['ai input too large', 'modelin işleyeceği veri çok büyük'],
  ['ai invalid output', 'modelin yanıtı kullanılamadı'],
  ['ai not configured', 'yapay zekâ yapılandırılmamış'],
  ['ai timeout', 'model zamanında yanıt vermedi'],
  ['ai unavailable', 'modele ulaşılamadı'],
  ['certificate invalid', 'geçersiz sertifika'],
  ['damaged pdf', 'bozuk PDF'],
  ['destination not active', 'hedef etkin değil'],
  ['document lost', 'belge bulunamadı'],
  ['encrypted pdf', 'parola korumalı PDF'],
  ['internal error', 'sistem içi hata'],
  ['lease lost', 'adım artık bu işleyiciye ait değil'],
  ['missing value', 'eksik değer'],
  ['not approved', 'onaylanmamış değer'],
  ['not reached', 'hedefe ulaşılamadı'],
  ['no answer', 'yanıt yok'],
  ['no document', 'belge yok'],
  ['no text', 'metin yok'],
  ['output too large', 'sonuç çok büyük'],
  ['pdf reader not limited', 'PDF okuyucuya bellek ve süre sınırı konamadı'],
  ['pdf reader stopped', 'PDF okuyucu durdu'],
  ['pdf too demanding', 'PDF için gereken bellek sınırı aşıyor'],
  ['refused by receiver', 'alıcı reddetti'],
  ['secret invalid', 'geçersiz imza anahtarı'],
  ['secret missing', 'imza anahtarı eksik'],
  ['text too long', 'metin çok uzun'],
  ['timeout', 'zaman aşımı'],
  ['too many pages', 'çok fazla sayfa'],
  ['worker lost', 'işleyiciye ulaşılamadı'],
]

/** What the step "Check rules" writes. Its summary can have several of them in a row. */
const CHECKS: readonly Sentence[] = [
  ['All checks passed.', 'Tüm kontroller başarılı.'],
  [
    '“{field}” is not a clear number, so the sum cannot be checked.',
    '“{field}” alanındaki sayı net olarak belirlenemediği için toplam kontrol edilemiyor.',
  ],
  ['“{field}” is not a clear number.', '“{field}” alanındaki sayı net olarak belirlenemedi.'],
  [
    '{fields} is {number}, but “{field}” is {other}.',
    '{fields} toplamı {number}, ancak “{field}” alanındaki değer {other}.',
  ],
  [
    '“{field}” is {number}, below the minimum of {other}.',
    '“{field}” alanındaki değer ({number}) izin verilen en küçük değerin ({other}) altında.',
  ],
  [
    '“{field}” is {number}, above the maximum of {other}.',
    '“{field}” alanındaki değer ({number}) izin verilen en büyük değerin ({other}) üzerinde.',
  ],
  ['“{field}” is not a date like 2026-12-31.', '“{field}” 2026-12-31 biçiminde bir tarih değil.'],
  [
    '“{field}” ({number}) is after “{second}” ({other}).',
    '“{field}” tarihi ({number}), “{second}” tarihinden ({other}) sonra.',
  ],
  ['“{field}” is not one of: {values}.', '“{field}” şu değerlerden biri değil: {values}.'],
  ['“{field}” is missing.', '“{field}” eksik.'],
  ['“{field}” does not appear in the document.', '“{field}” belgede geçmiyor.'],
]

/** "net amount" is the key `net_amount`. */
const inTurkish = (name: string) => FIELDS[name.replaceAll(' ', '_')] ?? name

const SHAPES: Record<string, string> = {
  field: '[^”]+',
  second: '[^”]+',
  fields: '“[^”]+”(?: \\+ “[^”]+”)*',
  number: '[-+\\dE.]+',
  other: '[-+\\dE.]*[\\dE]',
}

const pattern = (sentence: string) =>
  sentence
    .replace(/[.*+?^$()[\]\\|]/g, '\\$&')
    .replace(/\{(\w+)\}/g, (_, name: string) => `(?<${name}>${SHAPES[name] ?? '.+?'})`)

/** The outputs that have a name of their own. All others are named by the owner of a workflow. */
const PORTS = [
  'No usable answer',
  'All checks pass',
  'A check fails',
  'Approved',
  'Otherwise',
  'Next',
] as const
const isPort = (name: string): name is (typeof PORTS)[number] =>
  (PORTS as readonly string[]).includes(name)

const fill = (sentence: string, values: Record<string, string>) =>
  sentence.replace(/\{(\w+)\}/g, (_, name: string) => {
    const value = values[name] ?? ''
    if (name === 'field' || name === 'second') return inTurkish(value)
    if (name === 'fields') return value.replace(/[^“”]+(?=”)/g, inTurkish)
    if (name === 'port') return isPort(value) ? tr[value] : value
    return value
  })

const sentences = SENTENCES.map(
  ([english, turkish]) => [new RegExp(`^${pattern(english)}$`, 's'), turkish] as const,
)
const checks = CHECKS.map(
  ([english, turkish]) => [new RegExp(`${pattern(english)}(?= |$)`, 'g'), turkish] as const,
)

/** A sentence of the server in the language of the interface. */
export function fromServer(text: string): string {
  if (language() !== 'tr') return text
  if (Object.hasOwn(tr, text)) return tr[text as keyof typeof tr]
  // The check of a draft writes the name of the step in front.
  const named = /^“(.+?)”: (.+)$/s.exec(text)
  if (named) return `“${named[1] ?? ''}”: ${fromServer(named[2] ?? '')}`
  for (const [english, turkish] of sentences) {
    const found = english.exec(text)
    if (found) return fill(turkish, found.groups ?? {})
  }
  return text
}

/** What the rules say if nothing is wrong. */
export const ALL_PASSED = 'All checks passed.'

/** The result of the rules. A message that the owner of a workflow wrote stays as it is. */
export function fromChecks(text: string): string {
  if (language() !== 'tr') return text
  return checks.reduce(
    (result, [english, turkish]) =>
      result.replace(english, (...found) => fill(turkish, found.at(-1) as Record<string, string>)),
    text,
  )
}
