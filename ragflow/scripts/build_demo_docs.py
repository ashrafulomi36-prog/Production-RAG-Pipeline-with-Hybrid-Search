"""Build the sample documents for the demo workspace (original text, no third-party content).

    pip install pymupdf
    python scripts/build_demo_docs.py --bengali-font path/to/NotoSansBengali.ttf

The Bengali font is only needed to draw that one PDF. Noto Sans Bengali is licensed
under the SIL Open Font License 1.1, which allows embedding it in documents.
"""

import argparse
import html as html_module
import json
import re
from pathlib import Path

import pymupdf

OUT = Path(__file__).resolve().parent.parent / "backend" / "demo_docs"
CSS = """
body { font-family: sans-serif; font-size: 11.5pt; line-height: 1.5; color: #111; }
h1 { font-size: 22pt; margin: 0 0 4pt 0; color: #1b2a6b; }
h2 { font-size: 15pt; margin: 14pt 0 4pt 0; color: #1b2a6b; }
p { margin: 0 0 8pt 0; }
.note { font-size: 9.5pt; color: #555; }
table { border-collapse: collapse; margin: 6pt 0 10pt 0; }
th, td { border: 1px solid #888; padding: 4pt 8pt; text-align: left; }
th { background: #e8ecfa; }
code, .f { font-family: monospace; background: #f1f1f1; padding: 1pt 3pt; }
"""
BN_CSS = CSS.replace("sans-serif", "BN, sans-serif")


def build(pages: list[str], path: Path, css: str = CSS, archive=None, title: str = "") -> None:
    doc = pymupdf.open()
    for html in pages:
        page = doc.new_page(width=595, height=842)
        rect = pymupdf.Rect(56, 56, 539, 786)
        spare, _ = page.insert_htmlbox(rect, html, css=css, archive=archive)
        assert spare >= 0, f"content overflows a page in {path.name}"
    doc.set_metadata({"title": title, "author": "RAGFlow demo", "subject": "Sample document"})
    doc.save(path, garbage=3, deflate=True)


def english_primer() -> None:
    pages = [
        """<h1>Hybrid Retrieval for Document Question Answering</h1>
<p class="note">A short primer. Sample document for the RAGFlow demo, written for this project.</p>
<h2>1. The idea</h2>
<p>Hybrid retrieval answers questions about documents by combining two ways of finding text:
dense retrieval, which compares the meaning of a question with the meaning of each passage,
and keyword retrieval with BM25, which rewards passages that contain the question's exact words.
Each method misses things the other finds, so combining them is more reliable than either alone.</p>
<h2>2. The pipeline in seven steps</h2>
<p>1. Extract the text of each document, using OCR for scanned pages.
2. Split the text into overlapping chunks.
3. Turn every chunk into an embedding vector.
4. At question time, search the vectors and the keyword index in parallel.
5. Merge the two ranked lists with Reciprocal Rank Fusion.
6. Re-score the best candidates with a cross-encoder reranker.
7. Give the top passages to a language model that must answer only from them and cite its sources.</p>""",
        """<h2>3. Chunking</h2>
<p>Documents are too long to embed whole, so they are cut into chunks. A typical starting point is chunks
of about 1,000 characters with an overlap of 150 characters. The overlap keeps a sentence that falls on a
boundary intact in at least one of the two neighbouring chunks.</p>
<p>Every chunk remembers the page it came from. This is what makes page citations possible later:
when an answer uses a chunk, the citation can point to that page of the original file.</p>
<h2>4. Why chunk size matters</h2>
<p>Very small chunks lose context, so a passage may no longer make sense by itself. Very large chunks
blur several topics into one vector and make the embedding less precise. Good chunking is a trade-off that
should be checked against real questions rather than chosen once and forgotten.</p>""",
        """<h2>5. Dense retrieval and BM25</h2>
<p>Dense retrieval is good at paraphrases. A question about "getting my money back" can find a passage about
refunds, even though the words differ. It is weaker on rare exact strings such as error codes, part numbers or names.</p>
<p>BM25 is the opposite. It finds exact terms very well, but it cannot connect words that merely mean the same thing.</p>
<h2>6. Reciprocal Rank Fusion</h2>
<p>Reciprocal Rank Fusion (RRF) merges ranked lists without needing to compare their scores.
For each passage, add up <span class="f">1 / (k + rank)</span> over every list that contains it.
The constant k is commonly set to 60, which stops the very top ranks from dominating.</p>
<p>Worked example: a passage ranked 1st by dense retrieval and 3rd by BM25 gets
1/61 + 1/63, which is about 0.0323. A passage that only one list found gets a smaller total,
so passages found by both methods rise to the top.</p>""",
        """<h2>7. Reranking</h2>
<p>A cross-encoder reads the question and one passage together and scores how well they match. It is more accurate than
comparing two separate vectors, but much slower, so it only looks at a short list. A common choice is to rerank the best 20
candidates from the fusion step and keep the top few.</p>
<h2>8. Grounded answers and citations</h2>
<p>The language model is told to answer only from the passages it is given and to cite them by number.
If the passages do not contain the answer, the system should say so instead of guessing.
Each citation is shown with its document name and page number, so a reader can open the source and check it.</p>
<p>A citation that points to a passage that was never retrieved is a sign of a made-up answer.
Checking every citation against the retrieved passages, and discarding any that do not match, is a cheap and effective safeguard.</p>""",
        """<h2>9. Known limitations</h2>
<p><b>OCR errors.</b> Scanned pages are read by software, which can confuse similar characters. Text from OCR should be treated as less certain than text taken directly from a digital file.</p>
<p><b>Tables and formulas.</b> Text extraction flattens tables into a stream of cells. Questions about a specific cell can fail when the row and column labels are far apart in the extracted text.</p>
<p><b>Languages.</b> Embedding models and rerankers are trained on uneven amounts of data per language. A reranker may work well in English and less well in another language, so results should be checked in each language that matters.</p>
<p><b>Missed passages.</b> If the right passage is not among the candidates, no later step can recover it. Measuring how often it is found, for example with recall at k, shows whether retrieval needs improving.</p>""",
    ]
    build(pages, OUT / "hybrid-retrieval-primer.pdf", title="Hybrid Retrieval for Document Question Answering")


def metrics_document() -> None:
    pages = [
        """<h1>Measuring Retrieval Quality</h1>
<p class="note">Sample document for the RAGFlow demo. It contains formulas and tables. All numbers are illustrative values made up for this demo; they are not measured results of any system.</p>
<h2>1. Metrics</h2>
<p>Let a question have a set of relevant passages, and let a system return a ranked list. Four common measures:</p>
<table>
<tr><th>Metric</th><th>Formula</th><th>Reads as</th></tr>
<tr><td>Precision@k</td><td><span class="f">|relevant &#8745; top-k| / k</span></td><td>How much of the top k is useful</td></tr>
<tr><td>Recall@k</td><td><span class="f">|relevant &#8745; top-k| / |relevant|</span></td><td>How much of what matters was found</td></tr>
<tr><td>MRR</td><td><span class="f">(1/|Q|) &#931; 1/rank_i</span></td><td>How early the first good passage appears</td></tr>
<tr><td>nDCG@k</td><td><span class="f">DCG@k / IDCG@k</span></td><td>Quality of the whole ordering, with gains discounted by position</td></tr>
</table>
<p>where DCG@k is the sum, for i = 1 to k, of <span class="f">rel_i / log2(i + 1)</span>, and IDCG@k is the best possible DCG@k.</p>
<h2>2. Worked example</h2>
<p>A question has 4 relevant passages. The top 5 results contain 3 of them.
Precision@5 = 3 / 5 = 0.60. Recall@5 = 3 / 4 = 0.75.</p>""",
        """<h2>3. Illustrative comparison of retrieval configurations</h2>
<p class="note">Table 1. Illustrative values only.</p>
<table>
<tr><th>Configuration</th><th>Recall@5</th><th>MRR</th><th>nDCG@10</th></tr>
<tr><td>Dense only</td><td>0.71</td><td>0.58</td><td>0.62</td></tr>
<tr><td>BM25 only</td><td>0.64</td><td>0.52</td><td>0.55</td></tr>
<tr><td>Hybrid (RRF)</td><td>0.82</td><td>0.67</td><td>0.71</td></tr>
<tr><td>Hybrid + rerank</td><td>0.82</td><td>0.74</td><td>0.77</td></tr>
</table>
<p>In this example, fusing the two retrievers raised Recall@5 from 0.71 to 0.82. Reranking did not change Recall@5, because it only reorders the same candidates, but it moved good passages higher, which shows up in MRR and nDCG.</p>
<h2>4. Example settings</h2>
<p class="note">Table 2. Settings used in the example pipeline.</p>
<table>
<tr><th>Setting</th><th>Value</th></tr>
<tr><td>Chunk size</td><td>1000 characters</td></tr>
<tr><td>Chunk overlap</td><td>150 characters</td></tr>
<tr><td>RRF constant k</td><td>60</td></tr>
<tr><td>Candidates sent to the reranker</td><td>20</td></tr>
<tr><td>Passages given to the language model</td><td>5</td></tr>
</table>""",
    ]
    build(pages, OUT / "retrieval-metrics.pdf", title="Measuring Retrieval Quality")


def plain_text(html: str) -> str:
    """The text of an HTML fragment, one line per block."""
    text = re.sub(r"</(p|h1|h2|tr)>", "\n", html)
    return html_module.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def bengali_document(font: Path) -> None:
    """Bengali needs complex-script shaping. PDFs that draw shaped glyphs directly lose their
    Unicode text on extraction, so each page is drawn as an image and carries an invisible,
    correctly ordered text layer (the same structure a searchable scan has)."""
    css = BN_CSS + "@font-face { font-family: BN; src: url(%s); }" % font.name
    archive = pymupdf.Archive(str(font.parent))
    pages = [
        """<h1>কৃত্রিম বুদ্ধিমত্তার পরিচিতি</h1>
<p class="note">রাগফ্লো ডেমোর জন্য লেখা নমুনা নথি।</p>
<h2>১. কৃত্রিম বুদ্ধিমত্তা কী?</h2>
<p>কৃত্রিম বুদ্ধিমত্তা হলো কম্পিউটার বিজ্ঞানের এমন একটি শাখা, যেখানে যন্ত্রকে মানুষের মতো চিন্তা করা, শেখা ও সিদ্ধান্ত নেওয়ার উপযোগী করে তোলা হয়। ইংরেজিতে একে আর্টিফিশিয়াল ইন্টেলিজেন্স বা সংক্ষেপে এআই বলা হয়।</p>
<h2>২. মানুষের বুদ্ধিমত্তা ও যন্ত্রের বুদ্ধিমত্তা</h2>
<p>মানুষ অভিজ্ঞতা থেকে শেখে। কৃত্রিম বুদ্ধিমত্তার ব্যবস্থাও ডেটা থেকে শেখে। তবে যন্ত্র নিজে থেকে কিছু বোঝে না; সে কেবল তার শেখা নিয়ম অনুযায়ী কাজ করে। তাই ডেটা যত ভালো হয়, ফলাফলও তত ভালো হয়।</p>""",
        """<h2>৩. যন্ত্র শিখন</h2>
<p>যন্ত্র শিখন কৃত্রিম বুদ্ধিমত্তার একটি গুরুত্বপূর্ণ অংশ। এতে কম্পিউটার ডেটা থেকে নিজে নিজে নিয়ম শেখে। যন্ত্র শিখন প্রধানত তিন প্রকার: তত্ত্বাবধানকৃত শিখন, তত্ত্বাবধানবিহীন শিখন এবং পুরস্কারভিত্তিক শিখন।</p>
<p><b>তত্ত্বাবধানকৃত শিখন:</b> এখানে কম্পিউটারকে সঠিক উত্তরসহ উদাহরণ দেওয়া হয়। যেমন, কোনো ইমেইল স্প্যাম কি না তা চেনা।</p>
<p><b>তত্ত্বাবধানবিহীন শিখন:</b> এখানে কোনো সঠিক উত্তর দেওয়া হয় না। কম্পিউটার নিজেই ডেটার মধ্যে মিল খুঁজে দল তৈরি করে। যেমন, ক্রেতাদের কেনাকাটার ধরন অনুযায়ী তাদের ভাগ করা।</p>
<p><b>পুরস্কারভিত্তিক শিখন:</b> এখানে কম্পিউটার চেষ্টা ও ভুলের মাধ্যমে শেখে। ভালো কাজের জন্য সে পুরস্কার পায়। যেমন, কোনো খেলায় জেতার কৌশল শেখা।</p>""",
        """<h2>৪. সম্ভাব্য ব্যবহার</h2>
<p>কৃষিতে ফসলের রোগ শনাক্তকরণ, স্বাস্থ্যসেবায় ছবি দেখে রোগ নির্ণয়ে সহায়তা এবং ভাষা প্রযুক্তিতে বাংলা লেখা চেনা ও অনুবাদ করা কৃত্রিম বুদ্ধিমত্তার সম্ভাব্য ব্যবহারের উদাহরণ।</p>
<h2>৫. নৈতিক বিষয়</h2>
<p>কৃত্রিম বুদ্ধিমত্তা ব্যবহারের সময় চারটি নৈতিক নীতি মনে রাখা জরুরি: ব্যক্তিগত তথ্যের সুরক্ষা, পক্ষপাতহীনতা, স্বচ্ছতা এবং জবাবদিহিতা।</p>
<p>ব্যক্তিগত তথ্যের সুরক্ষা মানে মানুষের অনুমতি ছাড়া তার তথ্য ব্যবহার না করা। পক্ষপাতহীনতা মানে কোনো গোষ্ঠীর প্রতি অন্যায্য আচরণ না করা। স্বচ্ছতা মানে সিদ্ধান্ত কীভাবে নেওয়া হলো তা ব্যাখ্যা করতে পারা। জবাবদিহিতা মানে ভুল হলে দায়িত্ব নেওয়া।</p>""",
    ]
    doc = pymupdf.open()
    for html in pages:
        scratch = pymupdf.open()
        sheet = scratch.new_page(width=595, height=842)
        spare, _ = sheet.insert_htmlbox(pymupdf.Rect(56, 56, 539, 786), html, css=css, archive=archive)
        assert spare >= 0, "Bengali page overflows"
        image = sheet.get_pixmap(dpi=200, colorspace=pymupdf.csGRAY).tobytes("png")
        page = doc.new_page(width=595, height=842)
        page.insert_image(page.rect, stream=image)
        left = page.insert_textbox(
            pymupdf.Rect(56, 56, 539, 786), plain_text(html), fontsize=6,
            fontname="BN", fontfile=str(font), render_mode=3,
        )
        assert left >= 0, "text layer overflows"
    doc.set_metadata({"title": "কৃত্রিম বুদ্ধিমত্তার পরিচিতি", "author": "RAGFlow demo"})
    doc.save(OUT / "ai-introduction-bn.pdf", garbage=3, deflate=True)


def damaged_bengali_document(font: Path) -> None:
    """A Bengali PDF whose glyphs are drawn without usable Unicode, like many real
    Bengali PDFs. Plain extraction returns broken text, which is exactly what the
    app's OCR repair is for. (Image-only scans are not supported by the app.)"""
    css = BN_CSS + "@font-face { font-family: BN; src: url(%s); }" % font.name
    pages = [
        """<h1>ডিজিটাল নিরাপত্তার মৌলিক নিয়ম</h1>
<p class="note">রাগফ্লো ডেমোর জন্য লেখা নমুনা নথি। এই নথির লেখা ইচ্ছাকৃতভাবে ওসিআরের মাধ্যমে পড়ার উপযোগী রাখা হয়েছে।</p>
<h2>১. শক্তিশালী পাসওয়ার্ড</h2>
<p>পাসওয়ার্ড কমপক্ষে বারো অক্ষরের হওয়া উচিত এবং এতে বড় হাতের অক্ষর, ছোট হাতের অক্ষর, সংখ্যা ও চিহ্ন মিশিয়ে ব্যবহার করতে হবে। একই পাসওয়ার্ড একাধিক অ্যাকাউন্টে ব্যবহার করা উচিত নয়।</p>
<h2>২. দুই ধাপের যাচাইকরণ</h2>
<p>পাসওয়ার্ডের পাশাপাশি মোবাইলে পাঠানো একটি কোড দিয়ে লগইন নিশ্চিত করাকে দুই ধাপের যাচাইকরণ বলা হয়। এতে কেউ পাসওয়ার্ড জেনে ফেললেও অ্যাকাউন্টে ঢুকতে পারে না।</p>""",
        """<h2>৩. ফিশিং</h2>
<p>ফিশিং হলো প্রতারণার একটি পদ্ধতি, যেখানে ভুয়া ইমেইল বা বার্তার মাধ্যমে ব্যবহারকারীকে ভুয়া ওয়েবসাইটে নিয়ে গিয়ে পাসওয়ার্ড বা ব্যক্তিগত তথ্য চুরি করা হয়।</p>
<p>ফিশিং চেনার তিনটি উপায় হলো: অপরিচিত প্রেরকের বার্তা, তাড়াহুড়ো করার চাপ এবং সন্দেহজনক লিঙ্ক।</p>
<h2>৪. সফটওয়্যার হালনাগাদ</h2>
<p>নিয়মিত সফটওয়্যার হালনাগাদ করলে পরিচিত দুর্বলতা বন্ধ হয়। তাই ফোন ও কম্পিউটারের হালনাগাদ বার্তা অবহেলা করা উচিত নয়।</p>""",
    ]
    build(pages, OUT / "digital-safety-bn-ocr.pdf", css=css,
          archive=pymupdf.Archive(str(font.parent)), title="ডিজিটাল নিরাপত্তার মৌলিক নিয়ম")


MANIFEST = {
    "documents": [
        {
            "file": "hybrid-retrieval-primer.pdf",
            "title": "Hybrid retrieval primer",
            "language": "en",
            "badge": "English PDF",
            "questions": [
                {"text": "Why combine dense retrieval with BM25?", "kind": "multi", "expect": "Each finds what the other misses: meaning versus exact terms."},
                {"text": "What overlap is suggested for chunks?", "kind": "fact", "expect": "150 characters (chunks of about 1,000)."},
                {"text": "What is the RRF constant k usually set to?", "kind": "fact", "expect": "60."},
                {"text": "Work out the RRF score for rank 1 in one list and rank 3 in another.", "kind": "fact", "expect": "1/61 + 1/63, about 0.0323."},
                {"text": "What does page 5 say about limitations?", "kind": "page", "expect": "OCR errors, tables and formulas, languages, missed passages."},
                {"text": "How should the system behave when the passages do not contain the answer?", "kind": "fact", "expect": "Say so instead of guessing."},
                {"text": "Which GPU does the author recommend for embedding?", "kind": "absent", "expect": "Not in the document: the answer should say so."},
            ],
        },
        {
            "file": "ai-introduction-bn.pdf",
            "title": "কৃত্রিম বুদ্ধিমত্তার পরিচিতি",
            "language": "bn",
            "badge": "Bengali PDF",
            "questions": [
                {"text": "কৃত্রিম বুদ্ধিমত্তা কী?", "kind": "bengali", "expect": "A branch of computer science that makes machines able to think, learn and decide."},
                {"text": "যন্ত্র শিখন কত প্রকার ও কী কী?", "kind": "bengali", "expect": "Three: supervised, unsupervised, reward-based."},
                {"text": "তত্ত্বাবধানবিহীন শিখনের একটি উদাহরণ দাও।", "kind": "bengali", "expect": "Grouping customers by shopping behaviour."},
                {"text": "নৈতিকতা সম্পর্কে পৃষ্ঠা ৩-এ কী বলা হয়েছে?", "kind": "page", "expect": "Four principles: privacy, fairness, transparency, accountability."},
                {"text": "What are the three kinds of machine learning in this document?", "kind": "multi", "expect": "Cross-language: answers the English question from Bengali text."},
                {"text": "বাংলাদেশে কতজন এআই প্রকৌশলী আছেন?", "kind": "absent", "expect": "Not in the document: the answer should say so."},
            ],
        },
        {
            "file": "retrieval-metrics.pdf",
            "title": "Measuring retrieval quality",
            "language": "en",
            "badge": "Tables and formulas",
            "questions": [
                {"text": "What is the MRR of Hybrid + rerank in Table 1?", "kind": "table", "expect": "0.74."},
                {"text": "Which configuration has the highest nDCG@10?", "kind": "table", "expect": "Hybrid + rerank (0.77)."},
                {"text": "How is Recall@k defined?", "kind": "table", "expect": "|relevant ∩ top-k| / |relevant|."},
                {"text": "In the worked example, what are Precision@5 and Recall@5?", "kind": "multi", "expect": "0.60 and 0.75."},
                {"text": "How many candidates go to the reranker?", "kind": "table", "expect": "20 (Table 2)."},
                {"text": "Why did reranking not change Recall@5?", "kind": "multi", "expect": "It only reorders the same candidates."},
                {"text": "How long does the reranking stage take?", "kind": "absent", "expect": "Not in the document: the answer should say so."},
            ],
        },
        {
            "file": "digital-safety-bn-ocr.pdf",
            "title": "ডিজিটাল নিরাপত্তার মৌলিক নিয়ম",
            "language": "bn",
            "badge": "Bengali · OCR repair",
            "ocr": True,
            "questions": [
                {"text": "শক্তিশালী পাসওয়ার্ড কেমন হওয়া উচিত?", "kind": "bengali", "expect": "At least twelve characters, mixed upper/lower case, digits and symbols, not reused (read by OCR)."},
                {"text": "দুই ধাপের যাচাইকরণ কী?", "kind": "bengali", "expect": "Confirming login with a code sent to the phone in addition to the password."},
                {"text": "ফিশিং চেনার তিনটি উপায় কী কী?", "kind": "bengali", "expect": "Unknown sender, pressure to hurry, suspicious links."},
                {"text": "What is phishing, according to this document?", "kind": "multi", "expect": "Cross-language: a deception using fake emails or messages to steal passwords or personal data."},
                {"text": "পাসওয়ার্ড ম্যানেজার কোনটি ভালো?", "kind": "absent", "expect": "Not in the document: the answer should say so."},
            ],
        },
    ]
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bengali-font", type=Path, required=True)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    english_primer()
    metrics_document()
    bengali_document(args.bengali_font.resolve())
    damaged_bengali_document(args.bengali_font.resolve())
    (OUT / "manifest.json").write_text(json.dumps(MANIFEST, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("built", sorted(p.name for p in OUT.iterdir()))


if __name__ == "__main__":
    main()
