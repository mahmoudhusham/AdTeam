import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import en from './locales/en.json';

export const resources = { en: { translation: en } } as const;

declare module 'i18next' {
  interface CustomTypeOptions {
    defaultNS: 'translation';
    resources: { translation: typeof en };
  }
}

void i18n.use(initReactI18next).init({
  resources,
  lng: 'en',
  fallbackLng: 'en',
  interpolation: { escapeValue: false },
  initAsync: false,
  returnNull: false,
});

/** Text direction for the UI language (Arabic later). */
export const uiDir = (lng: string = i18n.language): 'ltr' | 'rtl' =>
  ['ar', 'he', 'fa', 'ur'].includes(lng.split('-')[0]) ? 'rtl' : 'ltr';

export default i18n;

/** Untyped translate for plain helpers in lib/format.ts. */
export const plainT = (key: string, opts?: Record<string, unknown>): string =>
  i18n.t(key as never, opts as never) as unknown as string;
