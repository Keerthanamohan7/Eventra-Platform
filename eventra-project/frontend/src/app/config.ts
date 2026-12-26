export const HOST = 'http://localhost:5000';
export const API = HOST + '/api';
export const MULT: Record<string, number> = {
  General: 1,
  Silver: 1.3,
  Gold: 1.8,
  Platinum: 2.4,
  VIP: 3,
  Regular: 1,
  Premium: 1.8,
};
export const CATEGORIES = ['Music', 'Comedy', 'Theatre', 'Festival', 'Sports', 'Workshop'];
export const EMOJI: Record<string, string> = {
  Music: '🎤',
  Comedy: '😂',
  Theatre: '🎭',
  Festival: '🎪',
  Sports: '🏏',
  Workshop: '🛠',
};
export const img = (u?: string) => (!u ? '' : u.startsWith('http') || u.startsWith('data:') ? u : HOST + u);
