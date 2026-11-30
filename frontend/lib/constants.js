export const DESKS = [
  'Central Information Desk', 'Lost and Found', 'Lagos Region', 'South West Region', 'South South Region',
  'Northern Region', 'Europe Region', 'United States and Canada Region', 'Australia Region', 'Online Information Desk',
]
export const FOLLOW_UPS = ['I will message them on WhatsApp', 'They will come back to the desk', 'No follow-up needed']
export const SESSIONS = ['Thursday Evening', 'Friday Morning', 'Friday Evening', 'Saturday Morning', 'Saturday Vigil', 'Sunday Service']

// Team-only addresses, set on Vercel so they stay out of the repository
export const LOST_FORM_URL = process.env.NEXT_PUBLIC_LOST_FORM_URL || ''
export const LOST_SHEET_URL = process.env.NEXT_PUBLIC_LOST_SHEET_URL || ''

// Example lost items, shown until the records sheet is connected
export const SAMPLE_ITEMS = [
  { name: 'Black Samsung phone', desc: 'Cracked top corner, clear case with a red sticker inside.', session: 'Thursday Evening', by: 'Ada (Central desk)', out: null },
  { name: 'Brown leather wallet', desc: 'Two bank cards and a staff ID. No cash.', session: 'Friday Morning', by: 'Seyi (Lost and Found)', out: 'Collected by Ibrahim K. · ID matched the staff card · Friday 1:20 pm' },
  { name: 'Pink water bottle', desc: 'Child-size, unicorn print, name tag reads “Zara”.', session: 'Friday Morning', by: 'Ngozi (Lagos Region)', out: null },
  { name: 'Toyota car key', desc: 'Black fob on a blue lanyard with a church tag.', session: 'Friday Evening', by: 'Ada (Central desk)', out: null },
]
