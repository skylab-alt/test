import os
import ssl
import math
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import pandas as pd
from geopy.distance import geodesic
import json

# SSL 証明書エラーを回避
ssl._create_default_https_context = ssl._create_unverified_context

# ───────────────────────────────────────────────
# スクリプト配置ディレクトリ
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = SCRIPT_DIR
# お気に入り保存ファイルのパス
FAVORITES_FILE = os.path.join(BASE_DIR, 'favorites.json')
# ───────────────────────────────────────────────

# グローバル変数としてお気に入りデータを管理
favorites_map = {}

def create_gui():
    """GUIを生成して起動するメイン関数。"""
    # CSVパス
    path_names  = os.path.join(BASE_DIR, 'FEA_hyoujun-20250713170439.csv')
    path_coords = os.path.join(BASE_DIR, 'city_locations_full_japan.csv')

    # 地域マッピング
    title = {
        '北海道':   ['北海道'],
        '東北':     ['青森県','岩手県','宮城県','秋田県','山形県','福島県'],
        '関東':     ['茨城県','栃木県','群馬県','埼玉県','千葉県','東京都','神奈川県'],
        '中部':     ['新潟県','富山県','石川県','福井県','山梨県','長野県','岐阜県','静岡県','愛知県'],
        '近畿':     ['三重県','滋賀県','京都府','大阪府','兵庫県','奈良県','和歌山県'],
        '中国':     ['鳥取県','島根県','岡山県','広島県','山口県'],
        '四国':     ['徳島県','香川県','愛媛県','高知県'],
        '九州・沖縄':['福岡県','佐賀県','長崎県','熊本県','大分県','宮崎県','鹿児島県','沖縄県']
    }

    # 固定運賃表 (距離上限, 小型, 中型, 大型, トレーラー)
    distance_rates = [
        (10, 15790, 18060, 22540, 27940), (20, 17600, 20160, 25330, 31550),
        (30, 19410, 22270, 28120, 35160), (40, 21220, 24370, 30920, 38770),
        (50, 23040, 26480, 33710, 42380), (60, 24850, 28580, 36500, 45990),
        (70, 26660, 30690, 39290, 49600), (80, 28470, 32790, 42090, 53200),
        (90, 30280, 34890, 44880, 56810), (100, 32090, 37000, 47670, 60420),
        (110, 33910, 39090, 50390, 63930), (120, 35730, 41170, 53110, 67430),
        (130, 37550, 43260, 55830, 70940), (140, 39360, 45340, 58550, 74440),
        (150, 41180, 47430, 61270, 77950), (160, 43000, 49510, 64000, 81450),
        (170, 44820, 51600, 66720, 84960), (180, 46630, 53690, 69440, 88460),
        (190, 48450, 55770, 72160, 91970), (200, 50270, 57860, 74880, 95470)
    ]
    add_200 = {'小型車':3630,'中型車':4140,'大型車':5370,'トレーラー':6910}
    add_500 = {'小型車':9070,'中型車':10360,'大型車':13430,'トレーラー':17280}

    idx_map = {'小型車':1,'中型車':2,'大型車':3,'トレーラー':4}

    def get_fare(distance, vehicle):
        """距離と車種に応じて基本運賃を算出する。"""
        for max_km, *fares in distance_rates:
            if distance <= max_km:
                return fares[idx_map[vehicle]-1]
        base = distance_rates[-1][idx_map[vehicle]]
        if distance <= 500:
            extra = int((distance-200)//20) * add_200[vehicle]
        else:
            extra = int((500-200)//20)*add_200[vehicle] + int((distance-500)//50)*add_500[vehicle]
        return base + extra

    body_surcharge   = {'ウイング・箱':0, '平':3000, 'ユニック':10000, 'PG': 3000}
    bara_charge      = {'中型車':4000,'大型車':8000,'トレーラー':16000}
    surcharge_rate   = {'通常':1.0,'深夜割増':1.2,'早朝割増':1.2,'休日割増':1.2}

    # データ読み込み
    try:
        df_names  = pd.read_csv(path_names, encoding='shift_jis')
        df_coords = pd.read_csv(path_coords, encoding='utf-8', engine='python')
    except FileNotFoundError as e:
        messagebox.showerror('ファイルエラー', f'{e.filename} が見つかりません。')
        return
    except pd.errors.ParserError:
        df_coords = pd.read_csv(path_coords, sep=',', engine='python', on_bad_lines='skip')

    cols = df_coords.columns.tolist()
    lat_col, lon_col = ('緯度（代表点）', '経度（代表点）') if '緯度（代表点）' in cols else ('緯度', '経度')
    df_coords.rename(columns={'都道府県名':'prefecture','市区町村名':'city',lat_col:'latitude',lon_col:'longitude'}, inplace=True)
    df_coords = df_coords[['prefecture','city','latitude','longitude']].drop_duplicates()

    df_names['city'] = df_names['政令市･郡･支庁･振興局等'].fillna('') + df_names['市区町村'].fillna('')
    df_names.rename(columns={'都道府県':'prefecture'}, inplace=True)
    df = pd.merge(df_names[['prefecture','city']], df_coords, on=['prefecture','city'], how='left')
    pref_city_map = df.groupby('prefecture')['city'].apply(lambda x: sorted(list(set(x)))).to_dict()
    city_coords = { (r['prefecture'],r['city']):(r['latitude'],r['longitude']) for _,r in df.iterrows() if pd.notna(r['latitude']) }

    # ルートウィンドウの生成
    root = tk.Tk()
    root.title('全国運賃計算アプリ')
    root.geometry('700x800')

    # UIで使用する変数
    vars = {
        'start_region':tk.StringVar(), 'start_pref':tk.StringVar(), 'start_city':tk.StringVar(),
        'end_region':tk.StringVar(), 'end_pref':tk.StringVar(), 'end_city':tk.StringVar(),
        'vehicle':tk.StringVar(value='小型車'), 'body':tk.StringVar(value='ウイング・箱'),
        'time':tk.StringVar(value='通常'), 'bara_option':tk.StringVar(value='なし')
    }

    # --- 関数定義セクション ---
    def upd_prefs(region_key, pref_combo, city_combo):
        """地域選択に応じて都道府県のリストを更新する。"""
        vals = [p for p in title.get(vars[region_key].get(), []) if p in pref_city_map]
        pref_combo['values'] = vals
        pref_combo.set('')
        city_combo['values'] = []
        city_combo.set('')

    def upd_cities(pref_key, city_combo):
        """都道府県選択に応じて市区町村のリストを更新する。"""
        city_combo['values'] = pref_city_map.get(vars[pref_key].get(), [])
        city_combo.set('')

    def swap():
        """出発地と目的地の設定を入れ替える。"""
        a = {k:vars[k].get() for k in ['start_region','start_pref','start_city']}
        b = {k:vars[k].get() for k in ['end_region','end_pref','end_city']}
        vars['start_region'].set(b['end_region'])
        upd_prefs('start_region', pf1, ct1)
        vars['start_pref'].set(b['end_pref'])
        upd_cities('start_pref', ct1)
        vars['start_city'].set(b['end_city'])
        vars['end_region'].set(a['start_region'])
        upd_prefs('end_region', pf2, ct2)
        vars['end_pref'].set(a['start_pref'])
        upd_cities('end_pref', ct2)
        vars['end_city'].set(a['start_city'])

    # お気に入り機能の補助関数群
    def update_favorites_combobox():
        favorites_combo['values'] = list(favorites_map.keys())
        favorites_combo.set('')

    def load_favorites_from_file():
        global favorites_map
        try:
            with open(FAVORITES_FILE, 'r', encoding='utf-8') as f:
                favorites_map = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            favorites_map = {}
        update_favorites_combobox()

    def save_favorites_to_file():
        with open(FAVORITES_FILE, 'w', encoding='utf-8') as f:
            json.dump(favorites_map, f, ensure_ascii=False, indent=4)

    def save_favorite():
        if len(favorites_map) >= 5:
            messagebox.showwarning("登録上限", "お気に入りは5件まで登録できます。")
            return
        name = simpledialog.askstring("お気に入り登録", "この設定の登録名を入力してください:")
        if not name:
            return
        if name in favorites_map:
            messagebox.showerror("エラー", "同じ名前が既に存在します。")
            return
        settings = {key: var.get() for key, var in vars.items()}
        favorites_map[name] = settings
        save_favorites_to_file()
        update_favorites_combobox()
        messagebox.showinfo("成功", f"「{name}」をお気に入りに登録しました。")

    def load_favorite():
        selected_name = favorites_combo.get()
        if not selected_name:
            return
        settings = favorites_map.get(selected_name)
        if not settings:
            return
        # 連動するUIを更新しながら値をセット
        vars['start_region'].set(settings.get('start_region', ''))
        upd_prefs('start_region', pf1, ct1)
        vars['start_pref'].set(settings.get('start_pref', ''))
        upd_cities('start_pref', ct1)
        vars['start_city'].set(settings.get('start_city', ''))
        vars['end_region'].set(settings.get('end_region', ''))
        upd_prefs('end_region', pf2, ct2)
        vars['end_pref'].set(settings.get('end_pref', ''))
        upd_cities('end_pref', ct2)
        vars['end_city'].set(settings.get('end_city', ''))
        for key in ['vehicle', 'body', 'time', 'bara_option']:
            vars[key].set(settings.get(key, ''))

    def delete_favorite():
        selected_name = favorites_combo.get()
        if not selected_name:
            return
        if messagebox.askyesno("確認", f"「{selected_name}」を削除しますか？"):
            if selected_name in favorites_map:
                del favorites_map[selected_name]
                save_favorites_to_file()
                update_favorites_combobox()
                messagebox.showinfo("成功", "削除しました。")

    # オリジナルの計算処理
    def calculate():
        sp, sc, ep, ec = vars['start_pref'].get(), vars['start_city'].get(), vars['end_pref'].get(), vars['end_city'].get()
        if not all([sp, sc, ep, ec]):
            messagebox.showerror('エラー', '出発地と目的地を選択してください')
            return
        start_coords = city_coords.get((sp,sc))
        end_coords   = city_coords.get((ep,ec))
        if start_coords is None or end_coords is None:
            messagebox.showerror('エラー', '座標が見つかりません')
            return
        dist = geodesic(start_coords, end_coords).km
        vehicle, body_type, time_option, bara_option = (vars[k].get() for k in ['vehicle','body','time','bara_option'])
        base = get_fare(dist, vehicle)
        add_body = body_surcharge.get(body_type, 0)
        add_bara = 0
        if bara_option != 'なし':
            base_bara_charge = bara_charge.get(vehicle, 0)
            if base_bara_charge == 0 and vehicle in bara_charge.keys():
                messagebox.showwarning('警告', f'車種「{vehicle}」にバラ料金設定がありません。')
            if bara_option == 'バラ１':
                add_bara = base_bara_charge
            elif bara_option == 'バラ２':
                add_bara = int(base_bara_charge * 1.5)
        mult = surcharge_rate.get(time_option, 1.0)
        total_add = add_body + add_bara
        total = int((base + total_add) * mult)
        bara_msg = f" / バラ[{bara_option}]: ¥{add_bara:,}" if bara_option != 'なし' else ""
        msg = (f"基本運賃: ¥{base:,}\n"
               f"車体・オプション料金: ¥{total_add:,}\n"
               f"　 (車体: ¥{add_body:,}{bara_msg})\n"
               f"割増率: ×{mult:.1f}\n"
               "--------------------\n"
               f"合計: ¥{total:,}")
        messagebox.showinfo('運賃計算結果', msg)

    # --- GUIレイアウトセクション ---
    # お気に入りUI
    fav_frame = ttk.LabelFrame(root, text="お気に入り")
    fav_frame.pack(pady=10, padx=10, fill='x')
    favorites_combo = ttk.Combobox(fav_frame, state='readonly', width=30)
    favorites_combo.pack(side=tk.LEFT, expand=True, fill='x', padx=5, pady=5)
    ttk.Button(fav_frame, text="読込", command=load_favorite).pack(side=tk.LEFT, padx=(0,5))
    ttk.Button(fav_frame, text="登録", command=save_favorite).pack(side=tk.LEFT, padx=(0,5))
    ttk.Button(fav_frame, text="削除", command=delete_favorite).pack(side=tk.LEFT)

    # 出発地・目的地フレーム
    loc_frame = ttk.Frame(root)
    loc_frame.pack(pady=5, padx=10, fill='x')
    frm1 = ttk.LabelFrame(loc_frame, text="出発地")
    frm1.pack(side=tk.LEFT, expand=True, fill='x', padx=(0,5))
    ttk.Label(frm1, text='地域').grid(row=0, column=0, padx=5, pady=2, sticky='w')
    sr = ttk.Combobox(frm1, textvariable=vars['start_region'], values=list(title.keys()), state='readonly', width=15)
    sr.grid(row=0, column=1, padx=5, pady=2)
    sr.bind('<<ComboboxSelected>>', lambda e: upd_prefs('start_region', pf1, ct1))
    ttk.Label(frm1, text='都道府県').grid(row=1, column=0, padx=5, pady=2, sticky='w')
    pf1 = ttk.Combobox(frm1, textvariable=vars['start_pref'], state='readonly', width=15)
    pf1.grid(row=1, column=1, padx=5, pady=2)
    pf1.bind('<<ComboboxSelected>>', lambda e: upd_cities('start_pref', ct1))
    ttk.Label(frm1, text='市区町村').grid(row=2, column=0, padx=5, pady=2, sticky='w')
    ct1 = ttk.Combobox(frm1, textvariable=vars['start_city'], state='readonly', width=25)
    ct1.grid(row=2, column=1, padx=5, pady=2)

    # 入れ替えボタン
    ttk.Button(loc_frame, text='⇅', command=swap, width=3).pack(side=tk.LEFT, padx=5)

    frm2 = ttk.LabelFrame(loc_frame, text="目的地")
    frm2.pack(side=tk.LEFT, expand=True, fill='x', padx=(5,0))
    ttk.Label(frm2, text='地域').grid(row=0, column=0, padx=5, pady=2, sticky='w')
    er = ttk.Combobox(frm2, textvariable=vars['end_region'], values=list(title.keys()), state='readonly', width=15)
    er.grid(row=0, column=1, padx=5, pady=2)
    er.bind('<<ComboboxSelected>>', lambda e: upd_prefs('end_region', pf2, ct2))
    ttk.Label(frm2, text='都道府県').grid(row=1, column=0, padx=5, pady=2, sticky='w')
    pf2 = ttk.Combobox(frm2, textvariable=vars['end_pref'], state='readonly', width=15)
    pf2.grid(row=1, column=1, padx=5, pady=2)
    pf2.bind('<<ComboboxSelected>>', lambda e: upd_cities('end_pref', ct2))
    ttk.Label(frm2, text='市区町村').grid(row=2, column=0, padx=5, pady=2, sticky='w')
    ct2 = ttk.Combobox(frm2, textvariable=vars['end_city'], state='readonly', width=25)
    ct2.grid(row=2, column=1, padx=5, pady=2)

    # オプションフレーム
    opt_frame = ttk.Frame(root)
    opt_frame.pack(pady=10, padx=10)
    ttk.Label(opt_frame, text='車種').pack()
    ttk.Combobox(opt_frame, textvariable=vars['vehicle'], values=list(idx_map.keys()), state='readonly').pack(pady=2)
    ttk.Label(opt_frame, text='車体タイプ').pack()
    ttk.Combobox(opt_frame, textvariable=vars['body'], values=list(body_surcharge.keys()), state='readonly').pack(pady=2)
    ttk.Label(opt_frame, text='割増オプション').pack()
    ttk.Combobox(opt_frame, textvariable=vars['time'], values=list(surcharge_rate.keys()), state='readonly').pack(pady=2)
    ttk.Label(opt_frame, text='バラ積みオプション').pack()
    ttk.Combobox(opt_frame, textvariable=vars['bara_option'], values=['なし', 'バラ１', 'バラ２'], state='readonly').pack(pady=2)

    # ----- 履歴機能の構築 -----
    # 計算履歴を保存するリストおよび現在のページ番号
    history_entries = []
    current_page_var = tk.IntVar(value=1)

    def add_history_entry(summary: str):
        """新しい履歴を追加し、リストを最大30件に制限する。"""
        history_entries.insert(0, summary)
        if len(history_entries) > 30:
            history_entries.pop()
        current_page_var.set(1)
        update_page_buttons()
        update_history_display()

    def update_history_display():
        """現在のページに該当する履歴10件をリストボックスに表示する。"""
        history_listbox.delete(0, tk.END)
        total_pages = max(math.ceil(len(history_entries) / 10), 1)
        page = current_page_var.get()
        # 範囲内にページを調整
        page = max(1, min(page, total_pages))
        start_idx = (page - 1) * 10
        end_idx = start_idx + 10
        for entry in history_entries[start_idx:end_idx]:
            history_listbox.insert(tk.END, entry)
        highlight_current_page()

    def highlight_current_page():
        """ページボタンの強調表示を更新する。"""
        selected_page = current_page_var.get()
        for btn in page_buttons:
            btn_page = getattr(btn, '_page_num', None)
            if btn_page == selected_page:
                btn.configure(style="SelectedPage.TButton")
            else:
                btn.configure(style="Page.TButton")

    def show_history_page(page_num: int):
        current_page_var.set(page_num)
        update_history_display()

    def update_page_buttons():
        """総ページ数に合わせてページボタンのテキストと状態を設定する。"""
        total_pages = math.ceil(len(history_entries) / 10)
        if total_pages == 0:
            total_pages = 1
        for idx, btn in enumerate(page_buttons, start=1):
            if idx <= total_pages:
                btn.configure(state=tk.NORMAL)
                btn._page_num = idx  # type: ignore[attr-defined]
                btn.configure(text=str(idx), command=lambda n=idx: show_history_page(n))
            else:
                btn.configure(state=tk.DISABLED)
        highlight_current_page()

    # 履歴表示用のフレーム
    history_frame = ttk.LabelFrame(root, text="履歴")
    # 履歴フレームは高さ固定で配置し、計算ボタンが下部に隠れないようにする
    history_frame.pack(pady=10, padx=10, fill='x', expand=False)
    history_listbox = tk.Listbox(history_frame, height=10)
    history_listbox.pack(side=tk.TOP, fill='x', padx=5, pady=5)
    pages_frame = ttk.Frame(history_frame)
    pages_frame.pack(side=tk.TOP, pady=(0, 5))
    # ページボタンのスタイル
    page_style = ttk.Style()
    page_style.configure("Page.TButton", font=('Helvetica', 10))
    page_style.configure("SelectedPage.TButton", font=('Helvetica', 10, 'bold'))
    page_buttons = []
    for i in range(1, 4):
        btn = ttk.Button(pages_frame, text=str(i), width=3, style="Page.TButton")
        btn.configure(state=tk.DISABLED)
        btn.pack(side=tk.LEFT, padx=2)
        page_buttons.append(btn)
    update_page_buttons()
    update_history_display()

    # 計算処理を履歴追加と共に行う関数
    def calculate_with_history():
        sp, sc = vars['start_pref'].get(), vars['start_city'].get()
        ep, ec = vars['end_pref'].get(), vars['end_city'].get()
        # まず計算を実行
        calculate()
        # 全ての項目が入力されていることを確認
        if not all([sp, sc, ep, ec]):
            return
        start_coords = city_coords.get((sp, sc))
        end_coords   = city_coords.get((ep, ec))
        if start_coords is None or end_coords is None:
            return
        dist = geodesic(start_coords, end_coords).km
        vehicle = vars['vehicle'].get()
        body_type = vars['body'].get()
        time_option = vars['time'].get()
        bara_option = vars['bara_option'].get()
        base = get_fare(dist, vehicle)
        add_body = body_surcharge.get(body_type, 0)
        add_bara = 0
        if bara_option != 'なし':
            base_bara_charge = bara_charge.get(vehicle, 0)
            if bara_option == 'バラ１':
                add_bara = base_bara_charge
            elif bara_option == 'バラ２':
                add_bara = int(base_bara_charge * 1.5)
        mult = surcharge_rate.get(time_option, 1.0)
        total_add = add_body + add_bara
        total = int((base + total_add) * mult)
        summary = f"{sp}{sc} → {ep}{ec} | {dist:.1f}km | ¥{total:,}"
        add_history_entry(summary)

    # 計算ボタンのスタイル
    style = ttk.Style()
    style.configure("Accent.TButton", font=('Helvetica', 12, 'bold'))
    ttk.Button(root, text='計算', command=calculate_with_history, style="Accent.TButton").pack(pady=20, ipadx=20, ipady=5)

    # アプリケーション起動時の処理
    load_favorites_from_file()
    root.mainloop()

if __name__ == '__main__':
    create_gui()