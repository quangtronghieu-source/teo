# Kiểm tra giả lập Tèo (không tốn tiền): thay AI bằng câu trả lời có sẵn, chạy các kịch bản, kiểm tra trạng thái.
# Chạy: python3 kiem-tra/gia_lap.py   (cần playwright + chromium)
import json, re, sys, time, pathlib
from playwright.sync_api import sync_playwright

PAGE = 'file://' + str(pathlib.Path(__file__).resolve().parent.parent / 'teo.html')

# Câu trả lời giả của "AI" theo lời nghe được
def fake_answer(line):
    rules = [
        ('Ừ, cảm ơn em', {'traLoi': 'Dạ không có gì ạ! 😊'}),
        ('Ừ em.', {'traLoi': 'Dạ em xin phép không làm phiền nữa nha, cần gì cứ gọi Tèo ạ! 😊', 'tuIm': True}),
        ('Khách: Ừ.', {'traLoi': ''}),
        ('mở giúp chị chút nhạc', {'traLoi': 'Dạ chị thích nhạc không lời hay acoustic, để em nhờ anh Hiếu mở nha?'}),
        ('Dạ cha đang nói chuyện', {'traLoi': ''}),
        ('nãy em hỏi gì', {'traLoi': ''}),          # giả lập lỗi v4.4: AI vẫn im dù được gọi
        ('Xanh SM xin chào', {'traLoi': ''}),
        ('Cảm ơn quý khách', {'traLoi': ''}),
    ]
    for k, v in rules:
        if k in line: return v
    return {'traLoi': 'Dạ, em trả lời câu này nè. Câu thứ hai dài hơn một chút để thử tách câu!'}

def gemini_route(route):
    body = json.loads(route.request.post_data or '{}')
    last = body['contents'][-1]['parts']
    texts = ' '.join(p.get('text', '') for p in last)
    if 'traLoi' in json.dumps(body['generationConfig']['responseSchema']) and 'nghe' not in json.dumps(body['generationConfig']['responseSchema']):
        out = {'traLoi': 'Dạ Tèo chào anh chị, nhớ kiểm tra đồ nha! 😊'}      # lời chào cuối chuyến
    else:
        line = re.sub(r'^\[Kiểm tra[^\]]*\]\s*', '', last[0].get('text', ''))
        out = dict({'nghe': line, 'camXuc': 'vui'}, **fake_answer(line))
    route.fulfill(status=200, content_type='application/json', body=json.dumps({
        'candidates': [{'content': {'parts': [{'text': json.dumps(out, ensure_ascii=False)}]}}],
        'usageMetadata': {'promptTokenCount': 100, 'candidatesTokenCount': 20}}))

fails = []
def check(name, cond, info=''):
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else '  ' + str(info)))
    if not cond: fails.append(name)

with sync_playwright() as p:
    b = p.chromium.launch(args=['--autoplay-policy=no-user-gesture-required'])
    pg = b.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/generativelanguage.googleapis.com/**', gemini_route)
    pg.route('**/api.open-meteo.com/**', lambda r: r.abort())
    pg.goto(PAGE + '?test=1'); pg.wait_for_timeout(500)
    pg.evaluate("localStorage.setItem('teo.geminiKey','gia-lap')")

    print('Kịch bản (AI giả lập):')
    rep = pg.evaluate("""() => teoTest.runKichBan(async (text, note) => {
        const r = await fetch('https://generativelanguage.googleapis.com/x', {method:'POST', body: JSON.stringify({contents:[{parts:[{text:'[Kiểm tra] '+text}]}], generationConfig:{responseSchema:{properties:{nghe:1,traLoi:1}}}})});
        const j = await r.json(); return JSON.parse(j.candidates[0].content.parts[0].text); })""")
    print(rep)
    blocks = {b.split(' ===')[0].strip('= '): b for b in rep.split('=== ')[1:]}
    ilnoi = blocks['Khách ít nói']
    check('Khách cụt 2 lần → Tèo tự yên tĩnh', 'Đang chở khách → Yên tĩnh' in ilnoi, ilnoi)
    check('Yên tĩnh: khách "Ừ." → Tèo im', re.search(r'Khách: Ừ\.\n\s+→ \(Tèo im\)', ilnoi) is not None)
    check('Yên tĩnh: được nhờ mở nhạc → Tèo đáp, quay lại bình thường', 'Yên tĩnh → Đang chở khách' in ilnoi)
    loi = blocks['Lỗi im luôn (v4.4)']
    check('"Tèo ơi" mà AI im → Tèo vẫn đáp câu có sẵn', re.search(r'nãy em hỏi gì anh\?\n\s+→ Tèo: (Dạ, em đây ạ\.|Dạ, Tèo nghe đây!|Dạ có em ạ!)', loi) is not None, loi)
    check('Cuối chuyến có trò chuyện → lời chào riêng', 'Tèo chào anh chị, nhớ kiểm tra đồ' in rep)
    log = pg.evaluate("localStorage.getItem('teo.silentLog')") or ''
    check('Nhật ký "Tèo chọn im" có ghi câu khách nói với người khác', 'Dạ cha đang nói chuyện' in log, log)

    print('Tách câu và biểu tượng:')
    parts = pg.evaluate("teoTest.splitSentences('Dạ, anh khiêm tốn quá ạ. Tiếng Nhật của anh rất khá luôn đó! Anh có dự định quay lại Nhật không ạ?')")
    check('Tách thành nhiều câu', len(parts) >= 2, parts)
    check('Câu ngắn không bị tách vụn', pg.evaluate("teoTest.splitSentences('Dạ… À vâng.')") == ['Dạ… À vâng.'], pg.evaluate("teoTest.splitSentences('Dạ… À vâng.')"))
    check('Bỏ biểu tượng trước khi đọc', pg.evaluate("teoTest.noEmoji('Dạ có ạ! 😂 Hay quá ❤️')") == 'Dạ có ạ! Hay quá')
    check('Không lỗi JavaScript', not errs, errs)
    b.close()

    # Giọng nói bị treo: Tèo không được kẹt
    print('Giọng nói bị treo (máy chủ không trả lời):')
    b = p.chromium.launch(args=['--autoplay-policy=no-user-gesture-required'])
    pg = b.new_page()
    pg.route('**/texttospeech.googleapis.com/**', lambda r: None)   # treo luôn
    pg.goto(PAGE + '?test=1&audio=1'); pg.wait_for_timeout(300)
    pg.evaluate("localStorage.setItem('teo.ttsKey','gia-lap')")
    t0 = time.time()
    pg.evaluate("teoTest.speak('Câu thử một nè. Câu thử hai dài hơn chút xíu nha.')", )
    pg.wait_for_timeout(600)
    st = pg.evaluate('teoTest.state()')
    secs = time.time() - t0
    check('Hết treo sau giới hạn, Tèo không còn "đang nói"', st['talking'] is False, st)
    check('Thoát trong vòng 40 giây', secs < 40, secs)
    print('  (mất %.1f giây)' % secs)
    b.close()

print('\nKẾT QUẢ:', 'TẤT CẢ ĐẠT' if not fails else 'LỖI: ' + ', '.join(fails))
sys.exit(1 if fails else 0)
