/**
 * The example workflows in Turkish. A workflow that is made from one of them belongs to the person
 * who made it, so its names are saved in this language and are never translated again. The keys, the
 * labels a model chooses from and the names of collections are the same in both languages.
 */
import type { Schemas } from '../api/client'

type Template = Schemas['Template']

interface Words {
  name: string
  description: string
  /** The name of each step, by its ID. */
  steps: Record<string, string>
  /** Texts inside the settings of the steps, by the English text. */
  texts: Record<string, string>
}

const WORDS: Record<string, Words> = {
  'invoice-approval': {
    name: 'Fatura onayı',
    description: 'Tedarikçi faturasını okur, tutarları kontrol eder ve kayıttan önce onaya sunar.',
    steps: {
      start: 'Fatura geldi',
      read: 'Faturayı oku',
      extract: 'Bilgileri çıkar',
      check: 'Tutarları kontrol et',
      approve: 'Faturayı onayla',
      save: 'Faturayı kaydet',
    },
    texts: {
      'The supplier is the company that sends the invoice, not the customer.':
        'Tedarikçi, müşteri değil, faturayı düzenleyen şirkettir.',
      'Number of the invoice': 'Faturanın numarası',
      'Name of the company that sends the invoice': 'Faturayı düzenleyen şirketin adı',
      'VAT number of the supplier': 'Tedarikçinin vergi kimlik numarası',
      'Date of the invoice': 'Faturanın tarihi',
      'Date until which it has to be paid': 'Faturanın en geç ödeneceği tarih',
      'Currency of the amounts': 'Tutarların para birimi',
      'Total before VAT': 'KDV hariç toplam',
      'Amount of VAT': 'KDV tutarı',
      'Total to pay, including VAT': 'KDV dâhil ödenecek toplam',
      'Bank account for the payment': 'Ödemenin yapılacağı banka hesabı',
      'Compare the values with the document, especially the bank account and the total.':
        'Değerleri belgeyle karşılaştırın, özellikle banka hesabını ve toplamı kontrol edin.',
      'Result of the checks': 'Kontrollerin sonucu',
      Supplier: 'Tedarikçi',
      'VAT number': 'Vergi no',
      'Invoice number': 'Fatura no',
      'Invoice date': 'Fatura tarihi',
      'Due date': 'Son ödeme tarihi',
      Currency: 'Para birimi',
      Net: 'Net tutar',
      VAT: 'KDV',
      Total: 'Toplam',
      'Bank account': 'Banka hesabı',
    },
  },
  'contract-details': {
    name: 'Sözleşme bilgileri',
    description:
      'Sözleşmenin temel bilgilerini toplar. Yalnızca kontrollerden en az biri başarısız olursa sözleşmeyi incelemeye gönderir.',
    steps: {
      start: 'Sözleşme geldi',
      read: 'Sözleşmeyi oku',
      extract: 'Temel bilgileri çıkar',
      check: 'Bilgileri kontrol et',
      save: 'Bilgileri kaydet',
      review: 'Bilgileri incele',
      save_reviewed: 'İncelenen bilgileri kaydet',
    },
    texts: {
      'Title of the contract': 'Sözleşmenin başlığı',
      'Party that provides the service': 'Hizmeti veren taraf',
      'Party that receives the service': 'Hizmeti alan taraf',
      'First day of the contract': 'Sözleşmenin ilk günü',
      'Last day of the contract': 'Sözleşmenin son günü',
      'Notice period in days': 'Fesih bildirim süresi (gün)',
      'Fee per year': 'Yıllık ücret',
      'Currency of the fee': 'Ücretin para birimi',
      'Is the contract extended without a new agreement?':
        'Sözleşme yeni bir anlaşma olmadan uzuyor mu?',
      'People named as contacts': 'İlgili kişi olarak belirtilenler',
      'At least one check failed. Compare the values with the contract.':
        'En az bir kontrol başarısız oldu. Değerleri sözleşmeyle karşılaştırın.',
      'Result of the checks': 'Kontrollerin sonucu',
      Title: 'Başlık',
      Provider: 'Hizmet sağlayıcı',
      Customer: 'Müşteri',
      Start: 'Başlangıç',
      End: 'Bitiş',
      'Notice period (days)': 'Fesih bildirim süresi (gün)',
      'Annual fee': 'Yıllık ücret',
      Currency: 'Para birimi',
    },
  },
  'support-triage': {
    name: 'Destek taleplerini sınıflandırma',
    description:
      'Müşteri taleplerini konularına göre sınıflandırır. Şikâyetleri ve konusu belirsiz talepleri inceleme için bir görevliye yönlendirir.',
    steps: {
      start: 'Yeni talep',
      classify: 'Konuyu belirle',
      route: 'Kim ilgilenecek?',
      save: 'İlgili konunun kuyruğuna ekle',
      review: 'Konuyu doğrula',
      save_reviewed: 'Doğrulanan talebi ekle',
    },
    texts: {
      Customer: 'Müşteri',
      Message: 'Mesaj',
      'Invoices, payments, refunds and prices': 'Faturalar, ödemeler, iadeler ve fiyatlar',
      'Something does not work': 'Teknik sorunlar',
      'Users, access and changes of customer data':
        'Kullanıcılar, erişim ve müşteri bilgilerindeki değişiklikler',
      'The customer is unhappy or wants to cancel':
        'Müşteri memnun değil ya da iptal etmek istiyor',
      'Everything else, and requests that are not clear':
        'Diğer konular ve konusu belirsiz talepler',
      'Needs a person': 'Görevli incelemesi gerekiyor',
      'Approve if the topic is right. Reject it to handle the request outside this workflow.':
        'Konu doğruysa onaylayın. Talebi bu iş akışının dışında ele almak için reddedin.',
      'Proposed topic': 'Önerilen konu',
      'Reason of the model': 'Modelin gerekçesi',
    },
  },
}

/** Only these settings are words for people. Everything else is a key or a rule. */
const WORDY = new Set(['label', 'description', 'instructions'])

function translate(value: unknown, texts: Record<string, string>): unknown {
  if (Array.isArray(value)) return value.map((item) => translate(item, texts))
  if (typeof value !== 'object' || value === null) return value
  return Object.fromEntries(
    Object.entries(value).map(([key, item]) => [
      key,
      WORDY.has(key) && typeof item === 'string' ? (texts[item] ?? item) : translate(item, texts),
    ]),
  )
}

export function inTurkish(template: Template): Template {
  const words = WORDS[template.key]
  if (!words) return template
  return {
    ...template,
    name: words.name,
    description: words.description,
    graph: {
      ...template.graph,
      nodes: template.graph.nodes?.map((node) => ({
        ...node,
        name: words.steps[node.id] ?? node.name,
        config: translate(node.config, words.texts) as typeof node.config,
      })),
    },
  }
}
