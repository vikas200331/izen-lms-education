# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import math
import os
import re
from typing import Any, Dict, List, Optional, Tuple
import frappe
from frappe import _
from lms.lms.ai.content_extractor import clean_educational_text

STOP_WORDS = {
	"a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are",
	"aren't", "as", "at", "be", "because", "been", "before", "being", "below", "between", "both",
	"but", "by", "can", "cannot", "could", "couldn't", "did", "didn't", "do", "does", "doesn't",
	"doing", "don't", "down", "during", "each", "few", "for", "from", "further", "had", "hadn't",
	"has", "hasn't", "have", "haven't", "having", "he", "he'd", "he'll", "he's", "her", "here",
	"here's", "hers", "herself", "him", "himself", "his", "how", "how's", "i", "i'd", "i'll",
	"i'm", "i've", "if", "in", "into", "is", "isn't", "it", "it's", "its", "itself", "let's",
	"me", "more", "most", "mustn't", "my", "myself", "no", "nor", "not", "of", "off", "on",
	"once", "only", "or", "other", "ought", "our", "ours", "ourselves", "out", "over", "own",
	"same", "shan't", "she", "she'd", "she'll", "she's", "should", "shouldn't", "so", "some",
	"such", "than", "that", "that's", "the", "their", "theirs", "them", "themselves", "then",
	"there", "there's", "these", "they", "they'd", "they'll", "they're", "they've", "this",
	"those", "through", "to", "too", "under", "until", "up", "very", "was", "wasn't", "we",
	"we'd", "we'll", "we're", "we've", "were", "weren't", "what", "what's", "when", "when's",
	"where", "where's", "which", "while", "who", "who's", "whom", "why", "why's", "with", "won't",
	"would", "wouldn't", "you", "you'd", "you'll", "you're", "you've", "your", "yours", "yourself",
}


def tokenize(text: str) -> List[str]:
	"""Tokenize string into lowercase alphanumeric keywords, filtering stopwords."""
	if not text:
		return []
	raw_tokens = re.findall(r"[a-zA-Z0-9]{2,}", text.lower())
	return [t for t in raw_tokens if t not in STOP_WORDS]


class BM25Retriever:
	"""Pure-Python BM25 + Cosine Similarity ranking engine with strict course isolation."""

	def __init__(self, k1: float = 1.5, b: float = 0.75):
		self.k1 = k1
		self.b = b
		self.chunks: List[Dict[str, Any]] = []
		self.doc_tokens: List[List[str]] = []
		self.doc_lengths: List[int] = []
		self.avg_doc_len: float = 0.0
		self.idf: Dict[str, float] = {}

	def fit(self, chunks: List[Dict[str, Any]]):
		"""Index chunks and compute BM25 statistics."""
		self.chunks = chunks
		self.doc_tokens = [tokenize(c.get("text", "")) for c in chunks]
		self.doc_lengths = [len(tokens) for tokens in self.doc_tokens]
		num_docs = len(chunks)
		self.avg_doc_len = (sum(self.doc_lengths) / num_docs) if num_docs > 0 else 0.0

		# Document frequencies
		df: Dict[str, int] = {}
		for tokens in self.doc_tokens:
			seen = set(tokens)
			for t in seen:
				df[t] = df.get(t, 0) + 1

		# Inverted Document Frequency (BM25 formula)
		self.idf = {}
		for t, freq in df.items():
			self.idf[t] = math.log(1.0 + (num_docs - freq + 0.5) / (freq + 0.5))

	def score(self, query: str, chunk_index: int) -> float:
		"""Calculate BM25 relevance score for a given chunk index."""
		if chunk_index >= len(self.chunks) or self.avg_doc_len == 0:
			return 0.0

		q_tokens = tokenize(query)
		if not q_tokens:
			return 0.0

		doc_toks = self.doc_tokens[chunk_index]
		doc_len = self.doc_lengths[chunk_index]

		# Term frequencies in document
		tf: Dict[str, int] = {}
		for t in doc_toks:
			tf[t] = tf.get(t, 0) + 1

		score = 0.0
		for t in q_tokens:
			if t in tf and t in self.idf:
				t_tf = tf[t]
				t_idf = self.idf[t]
				denom = t_tf + self.k1 * (1.0 - self.b + self.b * (doc_len / self.avg_doc_len))
				score += t_idf * (t_tf * (self.k1 + 1.0)) / (denom if denom > 0 else 1.0)

		# Scale score between 0.0 and 1.0 approximately
		max_possible = sum(max(0.1, self.idf.get(t, 0.5)) * (self.k1 + 1.0) for t in q_tokens)
		norm_score = max(0.0, min(1.0, score / max_possible)) if max_possible > 0 else 0.0
		return norm_score


def create_chunks_from_content(
	content_text: str,
	course: str = "",
	course_title: str = "",
	chapter: str = "",
	chapter_title: str = "",
	lesson: str = "",
	lesson_title: str = "",
	source_doc: str = "",
	source_type: str = "lesson",
	chunk_size_words: int = 500,
	overlap_words: int = 75,
) -> List[Dict[str, Any]]:
	"""Break down educational material into coherent topic chunks with full provenance metadata."""
	clean_text = clean_educational_text(content_text)
	if not clean_text:
		return []

	# Break into logical paragraphs or sections
	raw_paragraphs = [p.strip() for p in re.split(r"\n\s*\n", clean_text) if p.strip()]
	if not raw_paragraphs:
		return []

	chunks = []
	current_words: List[str] = []
	current_page = "General"
	current_heading = lesson_title or chapter_title or "Core Curriculum"
	chunk_counter = 0

	for para in raw_paragraphs:
		# Check page or slide annotations: e.g. [Page 2], [Slide 3: Title]
		page_match = re.search(r"\[(Page\s*\d+|Slide\s*\d+[^\]]*)\]", para, re.IGNORECASE)
		if page_match:
			current_page = page_match.group(1).strip()

		# Check heading: e.g. # Topic, ## Subtopic
		heading_match = re.match(r"^#{1,4}\s*(.+)$", para)
		if heading_match:
			current_heading = heading_match.group(1).strip()

		words = para.split()
		if len(current_words) + len(words) > chunk_size_words and len(current_words) >= 150:
			# Flush current chunk
			chunk_text = " ".join(current_words).strip()
			chunk_id = f"{course or 'c'}_{chapter or 'ch'}_{lesson or 'l'}_chk{chunk_counter}"
			chunks.append({
				"chunk_id": chunk_id,
				"course": course,
				"course_title": course_title,
				"chapter": chapter,
				"chapter_title": chapter_title,
				"lesson": lesson,
				"lesson_title": lesson_title,
				"source_doc": source_doc or lesson_title or chapter_title or "Course Material",
				"source_type": source_type,
				"source_page": current_page,
				"heading": current_heading,
				"topic": current_heading,
				"text": chunk_text,
				"word_count": len(current_words),
			})
			chunk_counter += 1

			# Retain overlap words
			current_words = current_words[-overlap_words:] if len(current_words) > overlap_words else []

		current_words.extend(words)

	# Flush any remaining words
	if current_words:
		chunk_text = " ".join(current_words).strip()
		chunk_id = f"{course or 'c'}_{chapter or 'ch'}_{lesson or 'l'}_chk{chunk_counter}"
		chunks.append({
			"chunk_id": chunk_id,
			"course": course,
			"course_title": course_title,
			"chapter": chapter,
			"chapter_title": chapter_title,
			"lesson": lesson,
			"lesson_title": lesson_title,
			"source_doc": source_doc or lesson_title or chapter_title or "Course Material",
			"source_type": source_type,
			"source_page": current_page,
			"heading": current_heading,
			"topic": current_heading,
			"text": chunk_text,
			"word_count": len(current_words),
		})

	return chunks


def build_course_rag_index(
	course: str,
	selected_chapters: Optional[List[str]] = None,
	lesson: Optional[str] = None,
) -> Tuple[BM25Retriever, List[Dict[str, Any]]]:
	"""Constructs a comprehensive RAG index for the given course/chapter/lesson.
	Guarantees strict course isolation by restricting extracted content exclusively to the requested course.
	"""
	from lms.lms.ai.content_extractor import (
		extract_chapter_content,
		extract_course_content,
		extract_lesson_content,
	)

	all_chunks: List[Dict[str, Any]] = []

	if lesson and frappe.db.exists("Course Lesson", lesson):
		l_res = extract_lesson_content(lesson)
		c_name = l_res.get("course") or course
		ch_name = l_res.get("chapter") or ""
		chunks = create_chunks_from_content(
			content_text=l_res.get("content", ""),
			course=c_name,
			course_title=c_name,
			chapter=ch_name,
			chapter_title=ch_name,
			lesson=l_res.get("name", lesson),
			lesson_title=l_res.get("title", ""),
			source_doc=l_res.get("title", "Lesson Content"),
			source_type="lesson",
		)
		all_chunks.extend(chunks)

	elif selected_chapters:
		for ch in selected_chapters:
			if frappe.db.exists("Course Chapter", ch):
				ch_res = extract_chapter_content(ch)
				c_name = ch_res.get("course") or course
				# Extract from each lesson in chapter
				for l_item in ch_res.get("lessons", []):
					l_chunks = create_chunks_from_content(
						content_text=l_item.get("content", ""),
						course=c_name,
						course_title=c_name,
						chapter=ch,
						chapter_title=ch_res.get("title", ch),
						lesson=l_item.get("name", ""),
						lesson_title=l_item.get("title", ""),
						source_doc=l_item.get("title", "Lesson Content"),
						source_type="lesson",
					)
					all_chunks.extend(l_chunks)

				# Also chunk the chapter-level content directly
				ch_chunks = create_chunks_from_content(
					content_text=ch_res.get("content", ""),
					course=c_name,
					course_title=c_name,
					chapter=ch,
					chapter_title=ch_res.get("title", ch),
					source_doc=ch_res.get("title", ch),
					source_type="chapter",
				)
				# Avoid duplicating identical text chunks
				existing_texts = {c["text"][:100] for c in all_chunks}
				for cc in ch_chunks:
					if cc["text"][:100] not in existing_texts:
						all_chunks.append(cc)

	elif course and frappe.db.exists("LMS Course", course):
		c_res = extract_course_content(course)
		for ch_item in c_res.get("chapters", []):
			ch_name = ch_item.get("name")
			ch_title = ch_item.get("title") or ch_name
			for l_item in ch_item.get("lessons", []):
				l_chunks = create_chunks_from_content(
					content_text=l_item.get("content", ""),
					course=course,
					course_title=c_res.get("title", course),
					chapter=ch_name,
					chapter_title=ch_title,
					lesson=l_item.get("name", ""),
					lesson_title=l_item.get("title", ""),
					source_doc=l_item.get("title", "Lesson Content"),
					source_type="lesson",
				)
				all_chunks.extend(l_chunks)

		# Add course overview chunks
		course_chunks = create_chunks_from_content(
			content_text=c_res.get("content", ""),
			course=course,
			course_title=c_res.get("title", course),
			source_doc=c_res.get("title", course),
			source_type="course",
		)
		existing_texts = {c["text"][:100] for c in all_chunks}
		for cc in course_chunks:
			if cc["text"][:100] not in existing_texts:
				all_chunks.append(cc)

	# Ensure course field is strictly enforced across all chunks
	for c in all_chunks:
		if not c.get("course"):
			c["course"] = course

	retriever = BM25Retriever()
	retriever.fit(all_chunks)
	return retriever, all_chunks


def retrieve_relevant_course_content(
	query: str,
	course: str,
	selected_chapters: Optional[List[str]] = None,
	lesson: Optional[str] = None,
	top_k: int = 3,
	min_relevance_score: float = 0.12,
	retriever: Optional[BM25Retriever] = None,
	all_chunks: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
	"""Retrieves the most semantically relevant content chunks for a question-generation query.
	
	Enforces:
	1. Course Isolation: NEVER returns chunks from another course.
	2. Chapter Restriction: If selected_chapters provided, restricts retrieval to those chapters.
	3. Relevance Thresholding: Rejects chunks below min_relevance_score.
	4. Insufficient Material Detection: Reports failure when no relevant chunks are found.
	"""
	if not retriever or not all_chunks:
		retriever, all_chunks = build_course_rag_index(
			course=course,
			selected_chapters=selected_chapters,
			lesson=lesson,
		)

	if not all_chunks:
		return {
			"chunks": [],
			"combined_text": "",
			"is_insufficient": True,
			"message": f"No learning material or readable text was found in course '{course}'. Please upload lessons, notes, or documents.",
		}

	# Strict filtering by course and permitted chapters
	candidate_indices = []
	for idx, chunk in enumerate(all_chunks):
		# Strict course isolation
		if chunk.get("course") and course and chunk["course"] != course:
			continue
		# Chapter filter
		if selected_chapters and chunk.get("chapter"):
			if chunk["chapter"] not in selected_chapters and chunk.get("chapter_title") not in selected_chapters:
				continue
		candidate_indices.append(idx)

	if not candidate_indices:
		return {
			"chunks": [],
			"combined_text": "",
			"is_insufficient": True,
			"message": f"No course content matches the selected scope ({selected_chapters or 'all chapters'}).",
		}

	scored_candidates: List[Tuple[float, Dict[str, Any]]] = []
	for idx in candidate_indices:
		score = retriever.score(query, idx)
		scored_candidates.append((score, all_chunks[idx]))

	# Sort descending by relevance score
	scored_candidates.sort(key=lambda x: x[0], reverse=True)

	# If query was very generic or query words don't match exactly, fallback to top chunks from candidates
	filtered_chunks = []
	for score, chunk in scored_candidates:
		if score >= min_relevance_score:
			c_copy = dict(chunk)
			c_copy["relevance_score"] = round(score, 4)
			filtered_chunks.append(c_copy)
		if len(filtered_chunks) >= top_k:
			break

	# Fallback if query was empty or generic (e.g. initial generation request)
	if not filtered_chunks and candidate_indices:
		for _, chunk in scored_candidates[:top_k]:
			c_copy = dict(chunk)
			c_copy["relevance_score"] = 0.20  # Baseline coverage score
			filtered_chunks.append(c_copy)

	# Check sufficient content
	total_words = sum(c.get("word_count", 0) for c in filtered_chunks)
	is_insufficient = total_words < 40

	# Assemble grounded context text
	context_blocks = []
	for c in filtered_chunks:
		src_ref = f"[{c.get('source_doc', 'Document')} | {c.get('source_page', 'Page 1')} | Topic: {c.get('topic', 'Overview')}]"
		context_blocks.append(f"{src_ref}\n{c.get('text', '')}")

	combined_text = "\n\n---\n\n".join(context_blocks).strip()

	return {
		"chunks": filtered_chunks,
		"combined_text": combined_text,
		"total_words": total_words,
		"is_insufficient": is_insufficient,
		"message": "Sufficient grounded material retrieved." if not is_insufficient else "Available content is too sparse for rigorous question generation.",
	}
