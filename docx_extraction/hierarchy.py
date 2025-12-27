
from typing import List, Tuple, Optional
import re
from copy import deepcopy
from unstructured.documents.elements import Element, Title, ListItem

class HierarchyBuilder:
    """
    Stateful builder to track and assign section hierarchy to a stream of elements.
    Handles both explicitly numbered headers (1., 1.1.) and implicit headers (Titles without numbers).
    """
    
    def __init__(self):
        # Stack entries: (depth, title_text)
        # Depth is 1-based (1 = Top Level)
        self.stack: List[Tuple[int, str]] = []
        self.last_numbered_depth = 0
        self.last_depth = 0
        self.last_element_was_title = False

    def process(self, elements: List[Element]) -> List[Element]:
        """
        Enriches elements with `section_path` metadata based on their position in the hierarchy.
        Returns a (potentially modified) list of elements.
        """
        enriched = deepcopy(elements)
        
        for el in enriched:
            self._update_state(el)
            
            # Assign path
            path = [entry[1] for entry in self.stack]
            el.section_path = path # For explicit checking
            
            # Also set in metadata for persistence
            if not hasattr(el, 'metadata'):
                from unstructured.documents.elements import ElementMetadata
                el.metadata = ElementMetadata()
                
            el.metadata.section_path = path

            # Update tracking for next iteration
            # We treat Title as a 'header' that can induce nesting
            if isinstance(el, Title):
                self.last_element_was_title = True
                if self.stack:
                    self.last_depth = self.stack[-1][0]
                else:
                    self.last_depth = 0
            else:
                self.last_element_was_title = False
            
        return enriched

    def _update_state(self, element: Element):
        """
        Updates the hierarchy stack based on the current element.
        """
        text = element.text.strip()
        if not text:
            return

        is_title = isinstance(element, Title)
        
        # Check for explicit numbering
        match = re.match(r"^(\d+(?:\.\d+)*)\.?\s+(.*)", text)
        
        if match and is_title:
            numbering = match.group(1)
            new_depth = numbering.count(".") + 1
            
            self._update_stack_explicit(new_depth, text)
            self.last_numbered_depth = new_depth
            
        elif is_title:
            # Non-numbered Title (Implicit)
            
            # Logic: If consecutively following another title, assume nesting (Child)
            if self.last_element_was_title:
                new_depth = self.last_depth + 1
            else:
                # If Content intervened, assume it's a sibling of the last header seen.
                # We default to maintaining depth rather than resetting to root, 
                # to avoid stranding subsections like "2.1.2" at the top level when "2.1.1" established depth.
                new_depth = max(self.last_numbered_depth + 1, self.last_depth)
            
            self._update_stack_implicit(new_depth, text)
            print(f"DEBUG: Implicit '{text[:15]}' -> NewDepth {new_depth} LastWasTitle {self.last_element_was_title} LastDepth {self.last_depth} Stack {self.stack}")
            
    def _update_stack_explicit(self, new_depth: int, text: str):
        """
        Update stack for an explicitly numbered header.
        Pop everything that is >= new_depth.
        """
        while self.stack and self.stack[-1][0] >= new_depth:
            self.stack.pop()
        self.stack.append((new_depth, text))

    def _update_stack_implicit(self, new_depth: int, text: str):
        """
        Update stack for an implicit (non-numbered) header.
        These are treated as "Content Headers".
        We treat them as siblings of each other at the same level relative to the parent.
        So we pop anything >= new_depth.
        """
        while self.stack and self.stack[-1][0] >= new_depth:
            self.stack.pop()
        self.stack.append((new_depth, text))
