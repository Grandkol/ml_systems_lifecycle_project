from transformers import AutoModelForCausalLM, AutoTokenizer
from pathlib import Path
import time
import torch

class LocalQwen:
    def __init__(self, model_path):
        """
        Загружает модель и токенизатор.
        """
        self.tokenizer = AutoTokenizer.from_pretrained(
            model_path,
            local_files_only=True
        )

        self.model = AutoModelForCausalLM.from_pretrained(
            model_path,
            dtype="auto",
            device_map="auto",
            local_files_only=True,
            use_kernels=False,
        )
        self.model.eval()

    @torch.inference_mode()
    def generate(
        self,
        question: str,
        system_prompt: str,
        max_new_tokens: int = 256,
    ) -> dict:
        """
        Генерирует ответ и возвращает метрики.
        """
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": question}
        ]
        text = self.tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False
        )
        model_inputs = self.tokenizer([text], return_tensors="pt", add_special_tokens=False).to(self.model.device)
        input_tokens = model_inputs["input_ids"].shape[-1]

        torch.cuda.reset_peak_memory_stats()
        memory_before = torch.cuda.memory_allocated()

        start_time = time.perf_counter()
        generated_ids = self.model.generate(
            **model_inputs,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            use_cache=True
        )

        end_time = time.perf_counter()
        generated_tokens = generated_ids[0, input_tokens:]
        output_tokens = generated_tokens.shape[-1]
        generation_time = end_time - start_time
        tokens_per_second = output_tokens / generation_time
        answer = self.tokenizer.decode(
            generated_tokens,
            skip_special_tokens=True
        )

        peak_memory = torch.cuda.max_memory_allocated()
        peak_memory_mb = peak_memory / (1024 ** 2)
        extra_memory_mb = (peak_memory - memory_before) / (1024 ** 2)

        return {
            "answer": answer,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "generation_time_seconds": generation_time,
            "tokens_per_second": tokens_per_second,
            "peak_vram_allocated_mb": peak_memory_mb,
            "generation_vram_extra_mb": extra_memory_mb,
        }
