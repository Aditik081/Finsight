import {
  Component,
  DestroyRef,
  ElementRef,
  OnInit,
  effect,
  inject,
  signal,
  viewChild
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpClient } from '@angular/common/http';
import {
  EMPTY,
  Observable,
  Subject,
  catchError,
  concat,
  defer,
  merge,
  switchMap,
  tap,
  timer
} from 'rxjs';
import {
  Api,
  Company,
  SentimentTrendResponse
} from './services/api';
import { Chart, registerables } from 'chart.js';

Chart.register(...registerables);

export interface AuthUser {
  id?: string;
  name: string;
  email: string;
}

@Component({
  selector: 'app-root',
  imports: [CommonModule, FormsModule],
  templateUrl: './app.html',
  styleUrl: './app.css'
})
export class App implements OnInit {
  // ---------------- AUTH STATE ----------------
  currentUser = signal<AuthUser | null>(null);
  authModalOpen = signal(false);
  isSignupMode = signal(false);
  authLoading = signal(false);
  authError = signal('');

  authName = '';
  authEmail = '';
  authPassword = '';

  // ---------------- SEARCH & DASHBOARD STATE ----------------
  searchText: string = '';
  searchResults = signal<Company[]>([]);
  searching = signal(false);
  searchError = signal('');

  selectedCompany = signal<Company | null>(null);
  companyLoading = signal(false);
  companyError = signal('');

  news = signal<any[]>([]);
  newsLoading = signal(false);
  newsError = signal('');

  stock = signal<any>(null);
  stockLoading = signal(false);
  stockError = signal('');

  aiInsights = signal('');
  aiLoading = signal(false);
  aiError = signal('');

  sentimentTrend = signal<SentimentTrendResponse | null>(null);
  sentimentTrendLoading = signal(false);
  sentimentTrendError = signal('');

  private chartCanvas =
    viewChild<ElementRef<HTMLCanvasElement>>('sentimentChart');

  private chart: Chart | null = null;
  private search$ = new Subject<string>();
  private selection$ = new Subject<string>();
  private api = inject(Api);
  private http = inject(HttpClient);
  private destroyRef = inject(DestroyRef);

  constructor() {
    effect((onCleanup) => {
      const canvas = this.chartCanvas()?.nativeElement;
      const data = this.sentimentTrend();

      if (canvas && data && data.trend.length > 0) {
        this.renderSentimentChart(canvas, data);
        onCleanup(() => this.destroyChart());
      }
    });
  }

  ngOnInit(): void {
    this.restoreSession();

    this.search$.pipe(
      switchMap(query => this.runSearch(query)),
      takeUntilDestroyed(this.destroyRef)
    ).subscribe();

    this.selection$.pipe(
      switchMap(ticker => this.loadCompany(ticker)),
      takeUntilDestroyed(this.destroyRef)
    ).subscribe();
  }

  // ---------------- AUTH METHODS ----------------

  private restoreSession(): void {
    const savedUser = localStorage.getItem('finsight_user');
    const savedToken = localStorage.getItem('finsight_token');
    if (savedUser && savedToken) {
      try {
        this.currentUser.set(JSON.parse(savedUser));
      } catch {
        this.logout();
      }
    }
  }

  openAuthModal(signup: boolean = false): void {
    this.isSignupMode.set(signup);
    this.authError.set('');
    this.authModalOpen.set(true);
  }

  closeAuthModal(): void {
    this.authModalOpen.set(false);
    this.authError.set('');
  }

  toggleAuthMode(): void {
    this.isSignupMode.update(v => !v);
    this.authError.set('');
  }

  submitAuth(): void {
    const email = this.authEmail.trim();
    const password = this.authPassword;
    const name = this.authName.trim();

    if (!email || !password || (this.isSignupMode() && !name)) {
      this.authError.set('Please fill in all required fields.');
      return;
    }

    this.authLoading.set(true);
    this.authError.set('');

    const endpoint = this.isSignupMode()
      ? 'http://https://finsight-wmjd.onrender.com/api/auth/signup'
      : 'http://https://finsight-wmjd.onrender.com/api/auth/login';

    const payload = this.isSignupMode()
      ? { name, email, password }
      : { email, password };

    this.http
      .post<{ token: string; user: AuthUser }>(endpoint, payload)
      .subscribe({
        next: (res) => {
          localStorage.setItem('finsight_token', res.token);
          localStorage.setItem('finsight_user', JSON.stringify(res.user));
          this.currentUser.set(res.user);
          this.authLoading.set(false);
          this.authPassword = '';
          this.closeAuthModal();
        },
        error: (err) => {
          this.authLoading.set(false);
          this.authError.set(
            err?.error?.detail || 'Authentication failed. Check credentials.'
          );
        }
      });
  }

  logout(): void {
    localStorage.removeItem('finsight_token');
    localStorage.removeItem('finsight_user');
    this.currentUser.set(null);
  }

  // ---------------- COMPANY SEARCH & LOAD ----------------

  searchCompany(): void {
    this.search$.next(this.searchText.trim());
  }

  openCompany(ticker: string): void {
    this.selection$.next(ticker);
  }

  private runSearch(query: string): Observable<unknown> {
    this.searchError.set('');
    this.searching.set(!!query);

    if (!query) {
      this.searchResults.set([]);
      return EMPTY;
    }

    return timer(300).pipe(
      switchMap(() => this.api.searchCompany(query)),
      tap(results => {
        this.searchResults.set(results);
        this.searching.set(false);
      }),
      catchError(err => {
        console.error('Company search failed:', err);
        this.searchResults.set([]);
        this.searching.set(false);
        this.searchError.set('Unable to search companies.');
        return EMPTY;
      })
    );
  }

  private loadCompany(ticker: string): Observable<unknown> {
    this.resetCompanyState();

    const company$ = this.api.getCompany(ticker).pipe(
      tap(data => {
        this.selectedCompany.set(data);
        this.companyLoading.set(false);
      }),
      catchError(err => {
        console.error('Company details failed:', err);
        this.companyLoading.set(false);
        this.companyError.set('Unable to load company details.');
        return EMPTY;
      })
    );

    const stock$ = this.api.getStock(ticker).pipe(
      tap(data => {
        this.stock.set(data);
        this.stockLoading.set(false);

        if (!data || data.c == null || data.c === 0) {
          this.stockError.set('Stock price is currently unavailable.');
        }
      }),
      catchError(err => {
        console.error('Stock fetch failed:', err);
        this.stockLoading.set(false);
        this.stockError.set('Unable to load stock data.');
        return EMPTY;
      })
    );

    const news$ = this.api.getCompanyNews(ticker).pipe(
      tap(data => {
        this.news.set(data);
        this.newsLoading.set(false);
      }),
      catchError(err => {
        console.error('News fetch failed:', err);
        this.newsLoading.set(false);
        this.newsError.set('Unable to load news.');
        return EMPTY;
      })
    );

    const ai$ = this.api.getAIInsights(ticker).pipe(
      tap(data => {
        this.aiInsights.set(data.ai_insights);
        this.aiLoading.set(false);
      }),
      catchError(err => {
        console.error('AI Insights fetch failed:', err);
        this.aiLoading.set(false);
        this.aiError.set('Unable to generate AI insights.');
        return EMPTY;
      })
    );

    const trend$ = this.api.getSentimentTrend(ticker).pipe(
      tap(response => {
        this.sentimentTrend.set(response.data);
        this.sentimentTrendLoading.set(false);
      }),
      catchError(err => {
        console.error('Sentiment trend fetch failed:', err);
        this.sentimentTrendLoading.set(false);
        this.sentimentTrendError.set('Unable to load sentiment trend.');
        return EMPTY;
      })
    );

    return merge(
      company$,
      stock$,
      concat(news$, defer(() => merge(ai$, trend$)))
    );
  }

  private resetCompanyState(): void {
    this.selectedCompany.set(null);
    this.companyLoading.set(true);
    this.companyError.set('');

    this.news.set([]);
    this.newsLoading.set(true);
    this.newsError.set('');

    this.stock.set(null);
    this.stockLoading.set(true);
    this.stockError.set('');

    this.aiInsights.set('');
    this.aiLoading.set(true);
    this.aiError.set('');

    this.sentimentTrend.set(null);
    this.sentimentTrendLoading.set(true);
    this.sentimentTrendError.set('');
  }

  private renderSentimentChart(
    canvas: HTMLCanvasElement,
    trendData: SentimentTrendResponse
  ): void {
    this.destroyChart();

    const labels = trendData.trend.map(item => item.date);
    const positiveData = trendData.trend.map(item => item.positive);
    const negativeData = trendData.trend.map(item => item.negative);
    const neutralData = trendData.trend.map(item => item.neutral);

    this.chart = new Chart(canvas, {
      type: 'line',
      data: {
        labels,
        datasets: [
          {
            label: 'Positive News',
            data: positiveData,
            borderColor: '#16a36a',
            backgroundColor: 'rgba(22, 163, 106, 0.12)',
            borderWidth: 3,
            tension: 0.35,
            fill: false
          },
          {
            label: 'Negative News',
            data: negativeData,
            borderColor: '#e04444',
            backgroundColor: 'rgba(224, 68, 68, 0.12)',
            borderWidth: 3,
            tension: 0.35,
            fill: false
          },
          {
            label: 'Neutral News',
            data: neutralData,
            borderColor: '#d69b25',
            backgroundColor: 'rgba(214, 155, 37, 0.12)',
            borderWidth: 3,
            tension: 0.35,
            fill: false
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            display: true,
            position: 'top'
          },
          tooltip: {
            enabled: true
          }
        },
        scales: {
          y: {
            beginAtZero: true,
            ticks: {
              precision: 0
            },
            title: {
              display: true,
              text: 'Number of news articles'
            }
          },
          x: {
            title: {
              display: true,
              text: 'Date'
            }
          }
        }
      }
    });
  }

  private destroyChart(): void {
    if (this.chart) {
      this.chart.destroy();
      this.chart = null;
    }
  }
}