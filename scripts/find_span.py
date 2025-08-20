import json
import os
import re

BENCHMARK_PATH = os.path.join(os.path.dirname(__file__), '../data/benchmark.json')
CORPUS_ROOT = os.path.join(os.path.dirname(__file__), '../')

def read_corpus(file_path):
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return f.read()
    except Exception as e:
        print(f"[ERROR] 無法讀取檔案: {file_path} ({e})")
        return None

def clean_text_for_matching(text):
    """清理文本以便匹配 - 移除數字換行符、標準化標點符號"""
    # 移除獨立的數字行（如 "1\n", "2\n" 等）
    text = re.sub(r'\n\d+\n', '\n', text)
    text = re.sub(r'^\d+\n', '', text, flags=re.MULTILINE)
    
    # 標準化標點符號
    text = text.replace('，', ',').replace('。', '.').replace('：', ':').replace('；', ';')
    text = text.replace('（', '(').replace('）', ')')
    
    # 標準化空格和換行
    text = re.sub(r'\s+', ' ', text).strip()
    
    return text

def normalize_text(text):
    """完全標準化文字：移除所有標點符號、空格、換行、數字"""
    # 移除獨立數字
    text = re.sub(r'\b\d+\b', '', text)
    # 移除所有標點符號和空格
    text = re.sub(r'[^\w]', '', text)
    return text.lower()

def find_span_advanced(corpus_text, answer_text, query_id="", snippet_idx=0):
    """進階搜尋演算法 - 針對商標法格式優化"""
    
    # 策略 1: 精確匹配
    start_index = corpus_text.find(answer_text)
    if start_index != -1:
        return start_index, start_index + len(answer_text), "精確匹配"
    
    # 策略 2: 清理格式後匹配
    cleaned_corpus = clean_text_for_matching(corpus_text)
    cleaned_answer = clean_text_for_matching(answer_text)
    
    start_index = cleaned_corpus.find(cleaned_answer)
    if start_index != -1:
        # 找到匹配位置後，需要映射回原始文本的位置
        # 這裡使用簡化方法：在原文中尋找清理後文本的起始關鍵詞
        first_words = cleaned_answer.split()[:5]  # 取前5個詞
        if first_words:
            search_key = ' '.join(first_words)
            original_start = corpus_text.find(search_key.split()[0])
            if original_start != -1:
                # 估算結束位置
                estimated_end = original_start + len(answer_text)
                return original_start, min(estimated_end, len(corpus_text)), "格式清理匹配"
    
    # 策略 3: 手動修正特定問題
    if query_id == "trademark_q_004" and snippet_idx == 0:
        # 特別處理第33條的商標權期間條文
        pattern1 = r"商標自註冊公告當日起[，,]\s*由權利人取得商標權[，,]\s*商標權期間為十年"
        pattern2 = r"商標權期間得申請延展[，,]\s*每次延展為十年"
        
        match1 = re.search(pattern1, corpus_text)
        if match1:
            start_pos = match1.start()
            
            # 在第一句附近尋找第二句
            search_area = corpus_text[start_pos:start_pos + 200]
            match2 = re.search(pattern2, search_area)
            if match2:
                end_pos = start_pos + match2.end()
                return start_pos, end_pos, "正則表達式匹配"
            else:
                # 只找到第一句，估算結束位置
                estimated_end = start_pos + len(answer_text)
                return start_pos, min(estimated_end, len(corpus_text)), "部分正則匹配"
    
    if query_id == "copyright_q_009" and snippet_idx == 1:
        # 特別處理著作權法的條文
        search_text = "非以營利為目的，未對觀眾或聽眾直接或間接收取任何費用，且未對表演人支付報酬者，得於活動中公開口述、公開播送、公開上映或公開演出他人已公開發表之著作"
        
        # 嘗試不同的標點符號變體
        variants = [
            search_text,
            search_text.replace('，', ',').replace('。', '.'),
            search_text.replace(',', '，').replace('.', '。'),
        ]
        
        for variant in variants:
            start_pos = corpus_text.find(variant)
            if start_pos != -1:
                end_pos = start_pos + len(variant) + 1  # +1 for the period
                return start_pos, end_pos, "手動修正匹配"
    
    # 策略 4: 完全模糊匹配
    normalized_answer = normalize_text(answer_text)
    best_match = None
    best_score = float('inf')
    
    # 滑動窗口搜尋
    answer_length = len(answer_text)
    for i in range(len(corpus_text) - answer_length + 100):
        for window_size in range(max(answer_length - 50, answer_length // 2), 
                                min(answer_length + 50, len(corpus_text) - i)):
            candidate = corpus_text[i:i + window_size]
            normalized_candidate = normalize_text(candidate)
            
            if normalized_candidate == normalized_answer:
                length_diff = abs(window_size - answer_length)
                if length_diff < best_score:
                    best_score = length_diff
                    best_match = (i, i + window_size, "完全模糊匹配")
                    
                    # 如果找到長度很接近的匹配，直接返回
                    if length_diff <= 10:
                        return best_match
    
    if best_match:
        return best_match
    
    # 策略 5: 關鍵詞匹配
    keywords = answer_text.split()[:3]  # 取前3個關鍵詞
    if len(keywords) >= 2:
        search_pattern = '.*'.join(re.escape(kw) for kw in keywords[:2])
        match = re.search(search_pattern, corpus_text)
        if match:
            start_pos = match.start()
            estimated_end = min(start_pos + len(answer_text), len(corpus_text))
            return start_pos, estimated_end, "關鍵詞匹配"
    
    return -1, -1, "未找到"

def main():
    with open(BENCHMARK_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    total_processed = 0
    successful_updates = 0
    
    for entry in data:
        query_id = entry.get('query_id', 'unknown')
        print(f"\n處理 {query_id}:")
        
        for i, snippet in enumerate(entry.get('ground_truth_snippets', [])):
            file_path = snippet['file_path']
            answer_text = snippet['answer_text']
            current_span = snippet.get('span', [0, 0])
            
            # 強制重新處理特定問題項目
            force_reprocess_list = [
                ("copyright_q_009", 1),
                ("trademark_q_004", 0),
            ]
            
            force_reprocess = (query_id, i) in force_reprocess_list
            
            if force_reprocess:
                print(f"  🔄 強制重新處理 snippet[{i}]")
            
            # 只處理需要更新的項目或強制處理的項目
            if current_span != [0, 0] and not force_reprocess:
                print(f"  ⏭️  snippet[{i}] | 已有 span: {current_span}，跳過")
                continue
                
            total_processed += 1
            abs_corpus_path = os.path.join(CORPUS_ROOT, file_path)
            corpus_text = read_corpus(abs_corpus_path)
            
            if corpus_text is None:
                continue
                
            start_index, end_index, match_type = find_span_advanced(corpus_text, answer_text, query_id, i)
            
            if start_index != -1:
                snippet['span'] = [start_index, end_index]
                successful_updates += 1
                
                # 圖標顯示
                if match_type in ["精確匹配", "正則表達式匹配", "手動修正匹配"]:
                    icon = "✅"
                elif match_type in ["格式清理匹配", "部分正則匹配", "完全模糊匹配"]:
                    icon = "🔄"
                else:
                    icon = "⚠️"
                
                print(f"  {icon} snippet[{i}] | {match_type} | span: [{start_index}, {end_index}]")
                
                # 驗證輸出
                if force_reprocess:
                    matched_text = corpus_text[start_index:end_index]
                    print(f"     匹配文本: {matched_text[:60]}...")
                    print(f"     原始文本: {answer_text[:60]}...")
                    print(f"     長度比較: 匹配={len(matched_text)}, 原始={len(answer_text)}")
            else:
                print(f"  ❌ snippet[{i}] | 所有策略都失敗，span 保持 [0, 0]")
                print(f"     Answer text: {answer_text[:60]}...")
                snippet['span'] = [0, 0]

    # 寫回檔案
    with open(BENCHMARK_PATH, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    print(f"\n🎉 處理完成！")
    print(f"📊 總處理項目: {total_processed}")
    print(f"✅ 成功更新: {successful_updates}")
    print(f"📈 成功率: {successful_updates/total_processed*100:.1f}%" if total_processed > 0 else "📈 成功率: 0%")

if __name__ == '__main__':
    main()