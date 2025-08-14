import requests
import sys
import os
import io
from datetime import datetime
from pathlib import Path

class StudyMateAPITester:
    def __init__(self, base_url="https://pdf-study-buddy-2.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.tests_run = 0
        self.tests_passed = 0
        self.uploaded_document_id = None

    def run_test(self, name, method, endpoint, expected_status, data=None, files=None, headers=None):
        """Run a single API test"""
        url = f"{self.api_url}/{endpoint}" if endpoint else f"{self.api_url}/"
        
        if headers is None:
            headers = {}
        
        self.tests_run += 1
        print(f"\n🔍 Testing {name}...")
        print(f"   URL: {url}")
        
        try:
            if method == 'GET':
                response = requests.get(url, headers=headers, timeout=30)
            elif method == 'POST':
                if files:
                    response = requests.post(url, files=files, data=data, headers=headers, timeout=60)
                else:
                    headers['Content-Type'] = 'application/json'
                    response = requests.post(url, json=data, headers=headers, timeout=30)
            elif method == 'DELETE':
                response = requests.delete(url, headers=headers, timeout=30)

            success = response.status_code == expected_status
            if success:
                self.tests_passed += 1
                print(f"✅ Passed - Status: {response.status_code}")
                try:
                    response_data = response.json()
                    print(f"   Response: {str(response_data)[:200]}...")
                    return True, response_data
                except:
                    return True, {}
            else:
                print(f"❌ Failed - Expected {expected_status}, got {response.status_code}")
                try:
                    error_detail = response.json()
                    print(f"   Error: {error_detail}")
                except:
                    print(f"   Error: {response.text[:200]}")
                return False, {}

        except Exception as e:
            print(f"❌ Failed - Error: {str(e)}")
            return False, {}

    def create_sample_pdf(self):
        """Create a simple PDF for testing"""
        try:
            # Try to create a simple PDF using reportlab if available
            try:
                from reportlab.pdfgen import canvas
                from reportlab.lib.pagesizes import letter
                
                buffer = io.BytesIO()
                p = canvas.Canvas(buffer, pagesize=letter)
                p.drawString(100, 750, "StudyMate Test Document")
                p.drawString(100, 700, "This is a test PDF document for StudyMate testing.")
                p.drawString(100, 650, "It contains sample text that can be processed and analyzed.")
                p.drawString(100, 600, "The AI should be able to answer questions about this content.")
                p.showPage()
                p.save()
                
                buffer.seek(0)
                return buffer.getvalue()
                
            except ImportError:
                # Fallback: create a minimal PDF manually
                # This is a very basic PDF structure
                pdf_content = """%PDF-1.4
1 0 obj
<<
/Type /Catalog
/Pages 2 0 R
>>
endobj

2 0 obj
<<
/Type /Pages
/Kids [3 0 R]
/Count 1
>>
endobj

3 0 obj
<<
/Type /Page
/Parent 2 0 R
/MediaBox [0 0 612 792]
/Contents 4 0 R
>>
endobj

4 0 obj
<<
/Length 100
>>
stream
BT
/F1 12 Tf
100 700 Td
(StudyMate Test Document) Tj
0 -50 Td
(This is a test PDF for StudyMate.) Tj
ET
endstream
endobj

xref
0 5
0000000000 65535 f 
0000000009 00000 n 
0000000058 00000 n 
0000000115 00000 n 
0000000206 00000 n 
trailer
<<
/Size 5
/Root 1 0 R
>>
startxref
356
%%EOF"""
                return pdf_content.encode('utf-8')
                
        except Exception as e:
            print(f"Warning: Could not create PDF: {e}")
            return None

    def test_root_endpoint(self):
        """Test the root API endpoint"""
        success, response = self.run_test(
            "Root API Endpoint",
            "GET",
            "",
            200
        )
        return success

    def test_upload_document(self):
        """Test document upload"""
        pdf_content = self.create_sample_pdf()
        if not pdf_content:
            print("❌ Skipping upload test - could not create PDF")
            return False
            
        files = {
            'file': ('test_document.pdf', pdf_content, 'application/pdf')
        }
        
        success, response = self.run_test(
            "Upload PDF Document",
            "POST",
            "documents/upload",
            200,
            files=files
        )
        
        if success and response.get('document', {}).get('id'):
            self.uploaded_document_id = response['document']['id']
            print(f"   Document ID: {self.uploaded_document_id}")
            
        return success

    def test_get_documents(self):
        """Test getting all documents"""
        success, response = self.run_test(
            "Get All Documents",
            "GET",
            "documents",
            200
        )
        
        if success:
            doc_count = len(response) if isinstance(response, list) else 0
            print(f"   Found {doc_count} documents")
            
        return success

    def test_ask_question(self):
        """Test asking a question about documents"""
        if not self.uploaded_document_id:
            print("❌ Skipping question test - no document uploaded")
            return False
            
        question_data = {
            "question": "What is this document about?"
        }
        
        success, response = self.run_test(
            "Ask Question About Document",
            "POST",
            "question",
            200,
            data=question_data
        )
        
        if success:
            answer = response.get('answer', '')
            citations = response.get('citations', [])
            confidence = response.get('confidence', 0)
            print(f"   Answer length: {len(answer)} characters")
            print(f"   Citations: {len(citations)}")
            print(f"   Confidence: {confidence:.2f}")
            
        return success

    def test_ask_question_no_documents(self):
        """Test asking a question when no relevant documents exist"""
        question_data = {
            "question": "What is the meaning of life in quantum physics?",
            "document_ids": ["non-existent-id"]
        }
        
        success, response = self.run_test(
            "Ask Question (No Relevant Documents)",
            "POST",
            "question",
            200,
            data=question_data
        )
        
        if success:
            answer = response.get('answer', '')
            print(f"   Answer: {answer[:100]}...")
            
        return success

    def test_delete_document(self):
        """Test deleting a document"""
        if not self.uploaded_document_id:
            print("❌ Skipping delete test - no document to delete")
            return False
            
        success, response = self.run_test(
            "Delete Document",
            "DELETE",
            f"documents/{self.uploaded_document_id}",
            200
        )
        
        return success

    def test_invalid_endpoints(self):
        """Test error handling for invalid requests"""
        print("\n🔍 Testing Error Handling...")
        
        # Test invalid file upload
        files = {
            'file': ('test.txt', b'This is not a PDF', 'text/plain')
        }
        
        success, _ = self.run_test(
            "Upload Invalid File Type",
            "POST",
            "documents/upload",
            400,
            files=files
        )
        
        # Test empty question
        empty_question = {"question": ""}
        success2, _ = self.run_test(
            "Ask Empty Question",
            "POST",
            "question",
            400,
            data=empty_question
        )
        
        # Test delete non-existent document
        success3, _ = self.run_test(
            "Delete Non-existent Document",
            "DELETE",
            "documents/non-existent-id",
            404
        )
        
        return success and success2 and success3

def main():
    print("🚀 Starting StudyMate API Tests")
    print("=" * 50)
    
    # Initialize tester
    tester = StudyMateAPITester()
    
    # Run all tests
    tests = [
        tester.test_root_endpoint,
        tester.test_get_documents,
        tester.test_upload_document,
        tester.test_get_documents,  # Test again after upload
        tester.test_ask_question,
        tester.test_ask_question_no_documents,
        tester.test_invalid_endpoints,
        tester.test_delete_document,
        tester.test_get_documents,  # Test again after delete
    ]
    
    for test in tests:
        try:
            test()
        except Exception as e:
            print(f"❌ Test failed with exception: {e}")
            tester.tests_run += 1
    
    # Print final results
    print("\n" + "=" * 50)
    print(f"📊 Test Results: {tester.tests_passed}/{tester.tests_run} tests passed")
    
    if tester.tests_passed == tester.tests_run:
        print("🎉 All tests passed!")
        return 0
    else:
        print("⚠️  Some tests failed")
        return 1

if __name__ == "__main__":
    sys.exit(main())