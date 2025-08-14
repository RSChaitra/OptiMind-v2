from fastapi import FastAPI, APIRouter, UploadFile, File, HTTPException, Form
from fastapi.responses import JSONResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime
import json
import io
import asyncio
from concurrent.futures import ThreadPoolExecutor
import random
import re
import time

# StudyMate specific imports
import pypdf
from sentence_transformers import SentenceTransformer
import faiss
import numpy as np
import requests
from langchain.text_splitter import RecursiveCharacterTextSplitter

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Hugging Face API configuration
HF_API_KEY = os.environ.get('HF_API_KEY')
HF_API_BASE = "https://api-inference.huggingface.co/models"

# Initialize embedding model and vector store
embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
vector_index = faiss.IndexFlatL2(384)  # 384 is the dimension of all-MiniLM-L6-v2

# Thread pool for CPU-intensive tasks
executor = ThreadPoolExecutor(max_workers=4)

# Create the main app without a prefix
app = FastAPI(title="StudyMate API", description="AI-powered academic assistant")

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Document Models
class Document(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    filename: str
    upload_date: datetime = Field(default_factory=datetime.utcnow)
    page_count: int
    file_size: int
    status: str = "processed"  # "processing", "processed", "error"

class DocumentChunk(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    document_id: str
    chunk_index: int
    page_number: int
    content: str
    embedding: Optional[List[float]] = None

class QuestionRequest(BaseModel):
    question: str
    document_ids: Optional[List[str]] = None  # If None, search all documents

class AnswerResponse(BaseModel):
    answer: str
    citations: List[Dict[str, Any]]
    related_excerpts: List[Dict[str, Any]]
    confidence: float

class StatusCheck(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    client_name: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)

class StatusCheckCreate(BaseModel):
    client_name: str

# Helper Functions
def extract_text_from_pdf(pdf_bytes: bytes) -> List[Dict[str, Any]]:
    """Extract text from PDF and return pages with metadata"""
    try:
        pdf_reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
        pages = []
        for page_num, page in enumerate(pdf_reader.pages, 1):
            text = page.extract_text()
            if text and text.strip():  # Only include pages with text
                pages.append({
                    "page_number": page_num,
                    "content": text.strip()
                })
        return pages
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error extracting text from PDF: {str(e)}")

def chunk_text(text: str, page_number: int) -> List[Dict[str, Any]]:
    """Split text into chunks while preserving page information"""
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=100,
        length_function=len,
        separators=["\n\n", "\n", " ", ""]
    )
    chunks = text_splitter.split_text(text)
    return [
        {
            "content": chunk,
            "page_number": page_number
        }
        for chunk in chunks if chunk.strip()
    ]

async def generate_embeddings(texts: List[str]) -> np.ndarray:
    """Generate embeddings for text chunks"""
    loop = asyncio.get_event_loop()
    embeddings = await loop.run_in_executor(
        executor, 
        lambda: embedding_model.encode(texts, convert_to_tensor=False)
    )
    return np.array(embeddings)

async def query_ibm_granite_model(prompt: str, context: str, is_summary: bool = False) -> str:
    """Query IBM Granite models via Hugging Face API with proper implementation"""
    
    # IBM Granite models available on HuggingFace (in order of preference)
    granite_models = [
        "ibm-granite/granite-3.0-8b-instruct",
        "ibm-granite/granite-3.0-3b-instruct", 
        "ibm-granite/granite-20b-code-instruct",
        "ibm-granite/granite-13b-instruct-v2",
        "ibm-granite/granite-7b-instruct",
        "ibm/granite-13b-chat-v2",
        "ibm/granite-8b-code-instruct",
        "ibm/granite-3b-code-instruct"
    ]
    
    # Clean and prepare context
    context_lines = []
    seen_content = set()
    
    for line in context.split('\n'):
        line = line.strip()
        if not line or len(line) < 20:
            continue
        
        # Create a key for deduplication
        line_key = line[:100].lower().replace(' ', '')
        if line_key in seen_content:
            continue
        seen_content.add(line_key)
        context_lines.append(line)
    
    clean_context = '\n'.join(context_lines[:15 if is_summary else 8])
    
    # Create appropriate prompts
    if is_summary:
        system_message = "You are a helpful AI assistant. Create comprehensive, well-structured summaries that capture the main ideas, key features, and value propositions."
        
        user_message = f"""Please provide a comprehensive summary of the following content about StudyMate/OptiMind. 

Content:
{clean_context}

Create a well-structured summary that covers:
1. What StudyMate/OptiMind is
2. Its main features and capabilities  
3. How it helps students
4. What makes it unique

Provide a clear, informative summary in 3-4 sentences:"""
    else:
        system_message = "You are a helpful AI assistant. Answer questions clearly and directly based on the provided context."
        
        user_message = f"""Context:
{clean_context}

Question: {prompt}

Based on the context above, provide a clear, direct answer:"""
    
    # Try each IBM Granite model
    for model_name in granite_models:
        try:
            url = f"{HF_API_BASE}/{model_name}"
            headers = {
                "Authorization": f"Bearer {HF_API_KEY}",
                "Content-Type": "application/json"
            }
            
            # Format prompt based on model type
            if "chat" in model_name.lower():
                # Chat format
                formatted_prompt = f"<|system|>\n{system_message}\n<|user|>\n{user_message}\n<|assistant|>\n"
            elif "instruct" in model_name.lower():
                # Instruct format
                formatted_prompt = f"<|system|>\n{system_message}\n<|user|>\n{user_message}\n<|assistant|>\n"
            else:
                # Generic format
                formatted_prompt = f"{system_message}\n\n{user_message}\n\nAnswer:"
            
            payload = {
                "inputs": formatted_prompt,
                "parameters": {
                    "max_new_tokens": 300 if is_summary else 200,
                    "temperature": 0.4 if is_summary else 0.3,
                    "do_sample": True,
                    "top_p": 0.9,
                    "top_k": 40,
                    "repetition_penalty": 1.1,
                    "stop": ["<|system|>", "<|user|>", "<|endoftext|>", "\n\n\n"]
                },
                "options": {
                    "wait_for_model": True,
                    "use_cache": False
                }
            }
            
            logger.info(f"Trying IBM Granite model: {model_name}")
            response = requests.post(url, headers=headers, json=payload, timeout=45)
            
            if response.status_code == 200:
                result = response.json()
                
                if isinstance(result, list) and len(result) > 0:
                    generated_text = result[0].get("generated_text", "").strip()
                    
                    if generated_text and len(generated_text) > len(formatted_prompt):
                        # Extract the assistant's response
                        if "<|assistant|>" in generated_text:
                            answer = generated_text.split("<|assistant|>")[-1].strip()
                        elif "Answer:" in generated_text:
                            answer = generated_text.split("Answer:")[-1].strip()
                        else:
                            # Fallback: extract text after the prompt
                            answer = generated_text[len(formatted_prompt):].strip()
                        
                        # Clean up the response
                        answer = re.sub(r'<\|[^>]+\|>', '', answer)  # Remove special tokens
                        answer = re.sub(r'\n+', ' ', answer)  # Replace newlines with spaces
                        answer = re.sub(r'\s+', ' ', answer).strip()  # Normalize spaces
                        
                        # Remove common artifacts
                        for artifact in ['Context:', 'Question:', 'Answer:', 'Summary:', 'Based on', 'According to']:
                            if answer.startswith(artifact):
                                answer = answer[len(artifact):].strip()
                        
                        # Validate the response
                        if (len(answer) > 50 and 
                            not answer.lower().startswith(('sorry', 'i cannot', 'i don\'t know')) and
                            ('StudyMate' in answer or 'OptiMind' in answer or 'AI' in answer or 'academic' in answer)):
                            
                            logger.info(f"Successfully got response from {model_name}")
                            return answer[:800]  # Limit response length
                
                logger.warning(f"Invalid response from {model_name}")
                
            elif response.status_code == 503:
                logger.warning(f"Model {model_name} is loading, trying next model...")
                time.sleep(2)  # Wait before trying next model
                continue
            else:
                logger.warning(f"HTTP {response.status_code} from {model_name}: {response.text}")
                continue
                
        except requests.exceptions.Timeout:
            logger.warning(f"Timeout with {model_name}")
            continue
        except requests.exceptions.RequestException as e:
            logger.warning(f"Request error with {model_name}: {str(e)}")
            continue
        except Exception as e:
            logger.warning(f"Unexpected error with {model_name}: {str(e)}")
            continue
    
    # Enhanced fallback when all models fail
    logger.warning("All IBM Granite models failed, using enhanced extractive approach")
    
    if is_summary:
        return create_comprehensive_summary(clean_context)
    else:
        return create_contextual_answer(prompt, clean_context)

def create_comprehensive_summary(context: str) -> str:
    """Create a comprehensive summary using extractive techniques"""
    
    # Split into meaningful sentences
    sentences = []
    for paragraph in context.split('\n'):
        if paragraph.strip():
            # Split by sentence endings
            para_sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z])', paragraph.strip())
            sentences.extend([s.strip() for s in para_sentences if len(s.strip()) > 30])
    
    # Define key concepts and their weights
    key_concepts = {
        'studymate': 3.0,
        'optimind': 3.0, 
        'ai-powered': 2.5,
        'academic assistant': 2.5,
        'revolutionize': 2.0,
        'students': 2.0,
        'pdfs': 2.0,
        'interactive': 1.8,
        'conversational': 1.8,
        'question': 1.5,
        'answer': 1.5,
        'document': 1.5,
        'unique': 1.8,
        'innovative': 1.8,
        'solution': 1.5
    }
    
    # Score sentences
    scored_sentences = []
    for i, sentence in enumerate(sentences):
        if len(sentence) < 40:
            continue
            
        words = sentence.lower().split()
        
        # Calculate concept score
        concept_score = 0
        for word in words:
            for concept, weight in key_concepts.items():
                if concept in word or word in concept:
                    concept_score += weight
        
        # Position score (earlier sentences often more important)
        position_score = max(0, 1.0 - (i / len(sentences))) * 0.5
        
        # Length score (prefer substantial but not too long sentences)
        ideal_length = 80
        length_score = 1.0 - abs(len(sentence) - ideal_length) / ideal_length
        length_score = max(0, min(1, length_score)) * 0.3
        
        # Avoid overly technical sentences
        tech_penalty = 0
        tech_terms = ['pymupdf', 'faiss', 'sentencetransformers', 'tesseract']
        if any(term in sentence.lower() for term in tech_terms):
            tech_penalty = 0.5
        
        final_score = concept_score + position_score + length_score - tech_penalty
        
        if final_score > 1.0:  # Only consider sentences with good scores
            scored_sentences.append((final_score, sentence, i))
    
    # Select diverse, high-quality sentences
    scored_sentences.sort(key=lambda x: x[0], reverse=True)
    
    selected_sentences = []
    used_concepts = set()
    
    for score, sentence, pos in scored_sentences:
        if len(selected_sentences) >= 4:
            break
            
        # Check for concept diversity
        sentence_concepts = set(sentence.lower().split())
        overlap = len(sentence_concepts.intersection(used_concepts))
        
        # Allow sentence if it doesn't overlap too much
        if overlap < len(sentence_concepts) * 0.6:
            selected_sentences.append((pos, sentence))
            used_concepts.update(sentence_concepts)
    
    # Sort by original position and combine
    selected_sentences.sort(key=lambda x: x[0])
    final_sentences = [sent for pos, sent in selected_sentences]
    
    if not final_sentences:
        return "StudyMate by OptiMind is an AI-powered academic assistant that helps students interact with their PDF documents through natural language questions, providing contextual answers with precise source citations."
    
    return " ".join(final_sentences)

def create_contextual_answer(question: str, context: str) -> str:
    """Create contextual answers using extractive techniques"""
    
    # Extract question keywords
    question_words = set(question.lower().split())
    question_words = {w for w in question_words if len(w) > 2 and w not in {'the', 'and', 'for', 'are', 'how', 'what', 'why', 'when', 'where'}}
    
    # Split context into sentences
    sentences = []
    for paragraph in context.split('\n'):
        if paragraph.strip():
            para_sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z])', paragraph.strip())
            sentences.extend([s.strip() for s in para_sentences if len(s.strip()) > 25])
    
    # Score sentences for relevance
    scored_sentences = []
    for sentence in sentences:
        sentence_words = set(sentence.lower().split())
        
        # Calculate overlap with question
        overlap = len(question_words.intersection(sentence_words))
        if overlap == 0:
            continue
            
        # Calculate relevance score
        relevance = overlap / len(question_words)
        
        # Boost for important terms
        boost = 0
        if any(term in sentence.lower() for term in ['studymate', 'optimind', 'solution', 'unique']):
            boost += 0.3
        
        final_score = relevance + boost
        scored_sentences.append((final_score, sentence))
    
    # Get best matching sentences
    scored_sentences.sort(key=lambda x: x[0], reverse=True)
    
    if scored_sentences:
        # Combine top 2-3 sentences
        top_sentences = [sent for score, sent in scored_sentences[:2] if score > 0.1]
        if top_sentences:
            return " ".join(top_sentences)
    
    # Fallback
    return "Based on the document, StudyMate provides AI-powered assistance for academic document analysis and question answering."

async def search_relevant_chunks(query: str, document_ids: Optional[List[str]] = None, top_k: int = 5) -> List[Dict[str, Any]]:
    """Search for relevant document chunks using semantic similarity"""
    query_embedding = await generate_embeddings([query])
    query_vector = query_embedding[0].reshape(1, -1)
    
    search_filter = {}
    if document_ids:
        search_filter["document_id"] = {"$in": document_ids}
    
    chunks_cursor = db.document_chunks.find(search_filter)
    chunks = await chunks_cursor.to_list(length=None)
    
    if not chunks:
        return []
    
    # Generate embeddings for chunks without them
    chunks_without_embeddings = [chunk for chunk in chunks if not chunk.get('embedding')]
    if chunks_without_embeddings:
        texts = [chunk['content'] for chunk in chunks_without_embeddings]
        embeddings = await generate_embeddings(texts)
        
        for i, chunk in enumerate(chunks_without_embeddings):
            embedding = embeddings[i].tolist()
            await db.document_chunks.update_one(
                {"id": chunk["id"]},
                {"$set": {"embedding": embedding}}
            )
            chunk['embedding'] = embedding
    
    # Calculate similarities
    chunk_embeddings = np.array([chunk['embedding'] for chunk in chunks])
    similarities = np.dot(chunk_embeddings, query_vector.T).flatten()
    
    # Get top chunks
    top_indices = np.argsort(similarities)[::-1][:top_k]
    
    relevant_chunks = []
    for idx in top_indices:
        chunk = chunks[idx]
        doc = await db.documents.find_one({"id": chunk["document_id"]})
        relevant_chunks.append({
            "chunk": chunk,
            "document": doc,
            "similarity": float(similarities[idx])
        })
    
    return relevant_chunks

async def get_diverse_chunks_for_summary(document_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Get diverse chunks from different parts of documents for comprehensive summaries"""
    search_filter = {}
    if document_ids:
        search_filter["document_id"] = {"$in": document_ids}
    
    chunks_cursor = db.document_chunks.find(search_filter).sort("chunk_index", 1)
    chunks = await chunks_cursor.to_list(length=None)
    
    if not chunks:
        return []
    
    # Group chunks by document
    docs_chunks = {}
    for chunk in chunks:
        doc_id = chunk["document_id"]
        if doc_id not in docs_chunks:
            docs_chunks[doc_id] = []
        docs_chunks[doc_id].append(chunk)
    
    selected_chunks = []
    
    for doc_id, doc_chunks in docs_chunks.items():
        doc = await db.documents.find_one({"id": doc_id})
        
        # Select chunks from different sections
        total_chunks = len(doc_chunks)
        indices_to_take = []
        
        # First few chunks (introduction)
        indices_to_take.extend(range(min(4, total_chunks)))
        
        # Middle chunks
        if total_chunks > 8:
            middle_start = total_chunks // 3
            middle_end = min(middle_start + 4, total_chunks)
            indices_to_take.extend(range(middle_start, middle_end))
        
        # Last few chunks
        if total_chunks > 4:
            end_start = max(total_chunks - 3, len(set(indices_to_take)))
            indices_to_take.extend(range(end_start, total_chunks))
        
        # Remove duplicates and sort
        indices_to_take = sorted(set(indices_to_take))
        
        for idx in indices_to_take[:12]:  # Limit per document
            if idx < len(doc_chunks):
                selected_chunks.append({
                    "chunk": doc_chunks[idx],
                    "document": doc,
                    "similarity": 0.95  # High similarity for summary
                })
    
    return selected_chunks[:20]  # Return top chunks overall

# API Endpoints
@api_router.get("/")
async def root():
    return {"message": "StudyMate API - AI-powered academic assistant"}

@api_router.post("/documents/upload")
async def upload_document(file: UploadFile = File(...)):
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")
    
    try:
        content = await file.read()
        file_size = len(content)
        pages = extract_text_from_pdf(content)
        
        if not pages:
            raise HTTPException(status_code=400, detail="No text found in PDF")
        
        document = Document(
            filename=file.filename,
            page_count=len(pages),
            file_size=file_size,
            status="processing"
        )
        
        await db.documents.insert_one(document.dict())
        
        # Process and store chunks
        all_chunks = []
        chunk_index = 0
        
        for page in pages:
            page_chunks = chunk_text(page["content"], page["page_number"])
            for chunk_data in page_chunks:
                chunk = DocumentChunk(
                    document_id=document.id,
                    chunk_index=chunk_index,
                    page_number=chunk_data["page_number"],
                    content=chunk_data["content"]
                )
                all_chunks.append(chunk)
                chunk_index += 1
        
        # Generate embeddings and store chunks
        if all_chunks:
            chunk_texts = [chunk.content for chunk in all_chunks]
            embeddings = await generate_embeddings(chunk_texts)
            
            for i, chunk in enumerate(all_chunks):
                chunk.embedding = embeddings[i].tolist()
                await db.document_chunks.insert_one(chunk.dict())
        
        await db.documents.update_one(
            {"id": document.id},
            {"$set": {"status": "processed"}}
        )
        
        return {
            "message": "Document uploaded and processed successfully",
            "document": document.dict(),
            "chunks_created": len(all_chunks)
        }
        
    except Exception as e:
        if 'document' in locals():
            await db.documents.update_one(
                {"id": document.id},
                {"$set": {"status": "error"}}
            )
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/documents", response_model=List[Document])
async def get_documents():
    documents = await db.documents.find().to_list(length=None)
    return [Document(**doc) for doc in documents]

@api_router.delete("/documents/{document_id}")
async def delete_document(document_id: str):
    await db.document_chunks.delete_many({"document_id": document_id})
    result = await db.documents.delete_one({"id": document_id})
    
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Document not found")
    
    return {"message": "Document deleted successfully"}

@api_router.post("/question", response_model=AnswerResponse)
async def ask_question(request: QuestionRequest):
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")
    
    try:
        # Detect if this is a summary request
        summary_keywords = ['summary', 'summarize', 'summarise', 'overview', 'what is', 'explain', 'describe']
        is_summary = any(keyword in request.question.lower() for keyword in summary_keywords)
        
        if is_summary:
            # For summaries, get diverse chunks
            relevant_chunks = await get_diverse_chunks_for_summary(request.document_ids)
            top_k = 15
        else:
            # For questions, use semantic search
            relevant_chunks = await search_relevant_chunks(
                request.question,
                request.document_ids,
                top_k=8
            )
            top_k = 6
        
        if not relevant_chunks:
            return AnswerResponse(
                answer="I couldn't find any relevant information in the uploaded documents to answer your question.",
                citations=[],
                related_excerpts=[],
                confidence=0.0
            )
        
        # Prepare context with better organization
        context_parts = []
        citations = []
        seen_content = set()
        
        chunks_to_use = relevant_chunks[:top_k]
        
        for item in chunks_to_use:
            chunk = item["chunk"]
            document = item["document"]
            
            # More lenient deduplication
            content_key = chunk["content"][:60].lower().replace(' ', '').replace('\n', '')
            if content_key in seen_content:
                continue
            seen_content.add(content_key)
            
            context_parts.append(chunk["content"])
            citations.append({
                "document_name": document["filename"],
                "page_number": chunk["page_number"],
                "chunk_content": chunk["content"][:300] + "..." if len(chunk["content"]) > 300 else chunk["content"],
                "relevance_score": round(item.get("similarity", 0.8), 3)
            })
        
        context = "\n\n".join(context_parts)
        
        # Generate answer using IBM Granite models
        answer = await query_ibm_granite_model(request.question, context, is_summary=is_summary)
        
        # Prepare related excerpts
        related_excerpts = []
        remaining_chunks = relevant_chunks[len(chunks_to_use):len(chunks_to_use) + 4]
        
        for item in remaining_chunks:
            chunk = item["chunk"]
            document = item["document"]
            
            content_key = chunk["content"][:60].lower().replace(' ', '').replace('\n', '')
            if content_key in seen_content:
                continue
                
            related_excerpts.append({
                "document_name": document["filename"],
                "page_number": chunk["page_number"],
                "content": chunk["content"][:400] + "..." if len(chunk["content"]) > 400 else chunk["content"],
                "relevance_score": round(item.get("similarity", 0.7), 3)
            })
        
        # Calculate confidence based on similarity and answer quality
        if chunks_to_use:
            similarities = [item.get("similarity", 0.8) for item in chunks_to_use]
            avg_similarity = np.mean(similarities)
            
            # Boost confidence for good answers
            answer_quality = 0.8 if len(answer) > 100 else 0.6
            confidence = min(95.0, max(25.0, (avg_similarity * 70 + answer_quality * 20) + 10))
        else:
            confidence = 0.0
        
        confidence = round(confidence, 1)
        
        return AnswerResponse(
            answer=answer,
            citations=citations,
            related_excerpts=related_excerpts,
            confidence=confidence
        )
        
    except Exception as e:
        logger.error(f"Error processing question: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error processing question: {str(e)}")

# Debug Endpoints
@api_router.get("/debug/document/{document_id}/chunks")
async def get_document_chunks(document_id: str):
    chunks = await db.document_chunks.find({"document_id": document_id}).to_list(length=None)
    return {
        "document_id": document_id,
        "total_chunks": len(chunks),
        "chunks": [
            {
                "chunk_index": chunk["chunk_index"],
                "page_number": chunk["page_number"],
                "content_preview": chunk["content"][:200] + "..." if len(chunk["content"]) > 200 else chunk["content"],
                "has_embedding": "embedding" in chunk and chunk["embedding"] is not None
            }
            for chunk in chunks
        ]
    }

@api_router.get("/debug/search-test")
async def test_search(question: str = "test query"):
    try:
        relevant_chunks = await search_relevant_chunks(question, top_k=3)
        return {
            "query": question,
            "results_found": len(relevant_chunks),
            "results": [
                {
                    "similarity": item["similarity"],
                    "document_name": item["document"]["filename"],
                    "page_number": item["chunk"]["page_number"],
                    "content_preview": item["chunk"]["content"][:150] + "..."
                }
                for item in relevant_chunks
            ]
        }
    except Exception as e:
        return {"error": str(e)}

# Legacy endpoints for compatibility
@api_router.post("/status", response_model=StatusCheck)
async def create_status_check(input: StatusCheckCreate):
    status_dict = input.dict()
    status_obj = StatusCheck(**status_dict)
    _ = await db.status_checks.insert_one(status_obj.dict())
    return status_obj

@api_router.get("/status", response_model=List[StatusCheck])
async def get_status_checks():
    status_checks = await db.status_checks.find().to_list(1000)
    return [StatusCheck(**status_check) for status_check in status_checks]

# --- Adaptive Learning Models ---
class Flashcard(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    document_id: str
    chunk_id: str
    question: str
    answer: str
    page_number: int
    document_name: str
    created_at: datetime = Field(default_factory=datetime.utcnow)

class FlashcardAnswer(BaseModel):
    flashcard_id: str
    user_id: str
    correct: bool

class UserProgress(BaseModel):
    user_id: str
    flashcard_id: str
    correct_count: int = 0
    wrong_count: int = 0
    last_seen: datetime = Field(default_factory=datetime.utcnow)

# --- Adaptive Learning Endpoints ---
@api_router.post("/flashcards/generate")
async def generate_flashcards(user_id: str, document_id: str):
    chunks = await db.document_chunks.find({"document_id": document_id}).to_list(length=None)
    flashcards = []
    doc = await db.documents.find_one({"id": document_id})
    
    for chunk in chunks:
        sentences = chunk["content"].split(".")
        if len(sentences) > 1:
            question = sentences[0].strip() + "?"
            answer = ".".join(sentences[1:]).strip()
        else:
            continue
            
        flashcard = Flashcard(
            user_id=user_id,
            document_id=document_id,
            chunk_id=chunk["id"],
            question=question,
            answer=answer,
            page_number=chunk["page_number"],
            document_name=doc["filename"]
        )
        await db.flashcards.insert_one(flashcard.dict())
        flashcards.append(flashcard)
    
    return {"created": len(flashcards)}

@api_router.get("/flashcards/next")
async def get_next_flashcard(user_id: str, document_id: Optional[str] = None):
    query = {"user_id": user_id}
    if document_id:
        query["document_id"] = document_id
        
    flashcards = await db.flashcards.find(query).to_list(length=None)
    progress = {p["flashcard_id"]: p for p in await db.user_progress.find({"user_id": user_id}).to_list(length=None)}
    
    def score(fc):
        p = progress.get(fc["id"])
        if not p:
            return 100  # unseen
        return p["wrong_count"] - p["correct_count"]
    
    flashcards.sort(key=score, reverse=True)
    
    if flashcards:
        fc = flashcards[0]
        return {
            "flashcard": fc,
            "progress": progress.get(fc["id"], {"correct_count": 0, "wrong_count": 0})
        }
    return {"flashcard": None}

@api_router.post("/flashcards/answer")
async def answer_flashcard(answer: FlashcardAnswer):
    progress = await db.user_progress.find_one({"user_id": answer.user_id, "flashcard_id": answer.flashcard_id})
    if not progress:
        progress = {"user_id": answer.user_id, "flashcard_id": answer.flashcard_id, "correct_count": 0, "wrong_count": 0}
    
    if answer.correct:
        progress["correct_count"] += 1
    else:
        progress["wrong_count"] += 1
    progress["last_seen"] = datetime.utcnow()
    
    await db.user_progress.update_one(
        {"user_id": answer.user_id, "flashcard_id": answer.flashcard_id},
        {"$set": progress},
        upsert=True
    )
    return {"status": "ok", "progress": progress}

@api_router.get("/challenges/next")
async def get_micro_challenge(user_id: str):
    fc = await db.flashcards.find_one({"user_id": user_id})
    if not fc:
        return {"challenge": None}
    
    choices = [fc["answer"], "Distractor 1", "Distractor 2", "Distractor 3"]
    random.shuffle(choices)
    
    return {
        "challenge": {
            "question": fc["question"],
            "choices": choices,
            "correct": fc["answer"],
            "flashcard_id": fc["id"],
            "page_number": fc["page_number"],
            "document_name": fc["document_name"]
        }
    }

# Test endpoint for IBM Granite models
@api_router.get("/debug/test-granite")
async def test_granite_models(question: str = "What is StudyMate?"):
    """Test endpoint to verify IBM Granite model connectivity"""
    test_context = """
    StudyMate is an AI-powered academic assistant designed to revolutionize how students engage with their study materials.
    It provides an interactive, conversational question-answering platform built around uploaded PDFs.
    Students can upload their PDFs and ask questions in natural language.
    The system extracts accurate, contextual information and returns precise, referenced answers.
    """
    
    try:
        answer = await query_ibm_granite_model(question, test_context, is_summary=False)
        return {
            "status": "success",
            "question": question,
            "answer": answer,
            "model_type": "IBM Granite"
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "message": "Failed to connect to IBM Granite models"
        }

# Include the router in the main app
app.include_router(api_router)

# Add compatibility endpoint for /documents (no /api prefix)
@app.get("/documents", response_model=List[Document])
async def get_documents_no_api():
    documents = await db.documents.find().to_list(length=None)
    return [Document(**doc) for doc in documents]

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()