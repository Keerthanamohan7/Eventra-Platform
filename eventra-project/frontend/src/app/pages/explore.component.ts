import { Component, OnInit, OnDestroy, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute } from '@angular/router';
import { ApiService } from '../core/api.service';
import { CATEGORIES } from '../config';
import { EventCardComponent } from '../shared/event-card.component';

@Component({
  selector: 'app-explore',
  standalone: true,
  imports: [FormsModule, EventCardComponent],
  template: `
    <h1>Explore concerts &amp; events</h1>

    <div class="row card" style="margin-bottom:20px;gap:8px">
      <input
        id="fq"
        placeholder="Search concert, artist, genre…"
        [(ngModel)]="f.q"
        (input)="onTextInput()"
        (keydown.enter)="applyImmediate()"
        (blur)="applyImmediate()"
        style="flex:1;min-width:180px"
      >
      <select id="ex-cat" [(ngModel)]="f.category" (change)="applyImmediate()">
        <option value="">All categories</option>
        @for (c of cats; track c) { <option [value]="c">{{ c }}</option> }
      </select>
      <select id="ex-genre" [(ngModel)]="f.genre" (change)="applyImmediate()">
        <option value="">All genres</option>
        @for (g of genres(); track g) { <option [value]="g">{{ g }}</option> }
      </select>
      <select id="ex-lang" [(ngModel)]="f.language" (change)="applyImmediate()">
        <option value="">All languages</option>
        @for (l of languages(); track l) { <option [value]="l">{{ l }}</option> }
      </select>
      <select id="ex-city" [(ngModel)]="f.city" (change)="applyImmediate()">
        <option value="">All cities</option>
        @for (c of cities(); track c) { <option [value]="c">{{ c }}</option> }
      </select>
      <input id="ex-date" type="date" [(ngModel)]="f.date" (change)="applyImmediate()" style="width:150px">
      <input
        id="fmin"
        inputmode="numeric"
        placeholder="Min ₹"
        [(ngModel)]="f.min_price"
        (input)="onPriceInput('min_price')"
        (keydown.enter)="applyImmediate()"
        style="width:95px"
      >
      <input
        id="fmax"
        inputmode="numeric"
        placeholder="Max ₹"
        [(ngModel)]="f.max_price"
        (input)="onPriceInput('max_price')"
        (keydown.enter)="applyImmediate()"
        style="width:95px"
      >
      <button id="ex-clear" (click)="clear()">Clear</button>
    </div>

    @if (activeFilters().length) {
      <div class="row" style="margin-bottom:16px;gap:6px">
        <span class="mu" style="font-size:13px">Active filters:</span>
        @for (filter of activeFilters(); track filter) {
          <span class="tag">{{ filter }}</span>
        }
      </div>
    }

    @if (loading()) {
      <div class="state-banner"><div class="icon">⏳</div>Searching events…</div>
    } @else if (error()) {
      <div class="state-banner bad">
        <div class="icon">⚠️</div>
        {{ error() }}
        <br><button (click)="load()" style="margin-top:10px">Retry</button>
      </div>
    } @else if (events().length === 0) {
      <p class="mu">No events match.</p>
    } @else {
      <p class="mu" style="margin-bottom:10px">Showing {{ events().length }} of {{ total() }} event(s)</p>
      <div class="grid">
        @for (e of events(); track e.id) {
          <app-event-card [e]="e" />
        }
      </div>

      @if (pages() > 1) {
        <div class="row" style="justify-content:center;margin-top:24px;gap:12px">
          <button [disabled]="page() <= 1" (click)="goPage(page() - 1)">← Previous</button>
          <span class="mu">Page {{ page() }} of {{ pages() }}</span>
          <button [disabled]="page() >= pages()" (click)="goPage(page() + 1)">Next →</button>
        </div>
      }
    }
  `,
})
export class ExploreComponent implements OnInit, OnDestroy {
  cats = CATEGORIES;
  cities = signal<string[]>([]);
  genres = signal<string[]>([]);
  languages = signal<string[]>([]);
  events = signal<any[]>([]);
  loading = signal(false);
  error = signal('');
  page = signal(1);
  pages = signal(1);
  total = signal(0);
  perPage = 12;

  f: any = { q: '', category: '', genre: '', language: '', city: '', date: '', min_price: '', max_price: '' };
  private typingTimer: any;

  constructor(private api: ApiService, private route: ActivatedRoute) {}

  ngOnInit() {
    this.f.q = this.route.snapshot.queryParamMap.get('q') || '';
    this.api.get('/events/meta').subscribe({
      next: (m: any) => {
        this.genres.set(m.genres || []);
        this.languages.set(m.languages || []);
        this.cities.set(m.cities || []);
      },
      error: () => {
        this.api.get('/venues').subscribe({
          next: (v: any) => this.cities.set([...new Set<string>((v || []).map((x: any) => x.city))]),
          error: () => {}
        });
      }
    });
    this.load();
  }

  ngOnDestroy() { clearTimeout(this.typingTimer); }

  onTextInput() {
    clearTimeout(this.typingTimer);
    this.typingTimer = setTimeout(() => { this.page.set(1); this.load(); }, 400);
  }

  onPriceInput(field: 'min_price' | 'max_price') {
    this.f[field] = String(this.f[field] || '').replace(/[^\d]/g, '');
    clearTimeout(this.typingTimer);
    this.typingTimer = setTimeout(() => { this.page.set(1); this.load(); }, 600);
  }

  applyImmediate() {
    clearTimeout(this.typingTimer);
    this.f.min_price = String(this.f.min_price || '').replace(/[^\d]/g, '');
    this.f.max_price = String(this.f.max_price || '').replace(/[^\d]/g, '');
    this.page.set(1);
    this.load();
  }

  goPage(p: number) {
    this.page.set(p);
    this.load();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  load() {
    this.loading.set(true);
    this.error.set('');
    this.api.get('/events', { ...this.f, page: this.page(), per_page: this.perPage }).subscribe({
      next: (r: any) => {
        if (Array.isArray(r)) {
          this.events.set(r);
          this.total.set(r.length);
          this.pages.set(1);
        } else {
          this.events.set(r.items || []);
          this.total.set(r.total ?? 0);
          this.pages.set(r.pages ?? 1);
          this.page.set(r.page ?? 1);
        }
        this.loading.set(false);
      },
      error: (e: any) => {
        this.error.set(e.error?.error || 'Failed to load events. Please try again.');
        this.loading.set(false);
      }
    });
  }

  clear() {
    clearTimeout(this.typingTimer);
    this.f = { q: '', category: '', genre: '', language: '', city: '', date: '', min_price: '', max_price: '' };
    this.page.set(1);
    this.load();
  }

  activeFilters(): string[] {
    const out: string[] = [];
    if (this.f.q) out.push(`"${this.f.q}"`);
    if (this.f.category) out.push(this.f.category);
    if (this.f.genre) out.push(this.f.genre);
    if (this.f.language) out.push(this.f.language);
    if (this.f.city) out.push(this.f.city);
    if (this.f.date) out.push(this.f.date);
    if (this.f.min_price) out.push(`≥ ₹${Number(this.f.min_price).toLocaleString('en-IN')}`);
    if (this.f.max_price) out.push(`≤ ₹${Number(this.f.max_price).toLocaleString('en-IN')}`);
    return out;
  }
}
